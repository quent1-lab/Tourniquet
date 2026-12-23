"""Sauvegarde, restauration et mise à jour de la base SQLite.

Pour PostgreSQL, ces opérations reviennent à ses propres outils (pg_dump, pg_restore).
"""

import os
import sqlite3
import tempfile
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

import sqlalchemy as sa
from alembic.script import ScriptDirectory

from tourniquet import base
from tourniquet.base import schema as t
from tourniquet.config import Config
from tourniquet.erreurs import Conflit, Introuvable, Invalide

GARDER = 30


def _fichier(config: Config) -> Path:
    url = sa.make_url(config.url_base)
    if url.get_backend_name() != "sqlite":
        raise Invalide("Sauvegarde réservée à SQLite ; utilisez les outils de votre base.")
    return Path(url.database)


def _controler(fichier: Path) -> str:
    """Vérifie une base et rend la version de son schéma."""
    try:
        with closing(sqlite3.connect(f"{fichier.resolve().as_uri()}?mode=ro", uri=True)) as b:
            if b.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise Invalide("La sauvegarde est abîmée.")
            if b.execute("PRAGMA foreign_key_check").fetchone():
                raise Invalide("La sauvegarde contient des références rompues.")
            version = b.execute("SELECT version_num FROM alembic_version").fetchone()
    except sqlite3.DatabaseError as e:
        raise Invalide(f"Ce fichier n'est pas une sauvegarde lisible ({e}).") from None
    if not version:
        raise Invalide("Cette base n'a pas de version de schéma.")
    return version[0]


def _copier(source: Path, cible: Path) -> None:
    """Copie cohérente, même si la base est en cours d'usage."""
    with closing(sqlite3.connect(source, timeout=30)) as s, closing(sqlite3.connect(cible, timeout=30)) as c:
        s.backup(c)


def _provisoire(dossier: Path) -> Path:
    descripteur, nom = tempfile.mkstemp(dir=dossier, prefix=".en-cours-", suffix=".db")
    os.close(descripteur)
    return Path(nom)


def _nettoyer(fichier: Path) -> None:
    for suffixe in ("", "-wal", "-shm", "-journal"):
        Path(f"{fichier}{suffixe}").unlink(missing_ok=True)


def sauvegarder(config: Config, motif: str = "auto", garder: int = GARDER) -> Path:
    source = _fichier(config)
    if not source.exists():
        raise Introuvable("Aucune base à sauvegarder.")
    dossier = config.sauvegardes
    dossier.mkdir(parents=True, exist_ok=True, mode=0o700)
    provisoire = _provisoire(dossier)
    try:
        _copier(source, provisoire)
        with closing(sqlite3.connect(provisoire)) as b:
            b.execute("PRAGMA journal_mode = DELETE")  # un seul fichier, facile à déplacer
        _controler(provisoire)
        cible = dossier / f"{datetime.now(UTC):%Y%m%dT%H%M%S%f}Z-{motif}.db"
        provisoire.replace(cible)
    finally:
        _nettoyer(provisoire)
    # Seules les sauvegardes du même motif tournent : les quotidiennes n'effacent pas les autres.
    for ancienne in sorted(dossier.glob(f"*Z-{motif}.db"))[:-garder]:
        ancienne.unlink()
    return cible


def restaurer(config: Config, sauvegarde: Path, forcer: bool = False) -> Path | None:
    """Remplace la base. Rend la copie de l'ancienne, s'il y en avait une."""
    cible = _fichier(config)
    if not sauvegarde.exists():
        raise Introuvable(f"Sauvegarde introuvable : {sauvegarde}")
    version = _controler(sauvegarde)
    connues = {r.revision for r in ScriptDirectory.from_config(base._alembic()).walk_revisions()}
    if version not in connues:
        raise Invalide("Cette sauvegarde vient d'une version plus récente de Tourniquet.")
    ancienne = None
    if cible.exists() and cible.stat().st_size:
        if not forcer:
            raise Conflit("Une base existe déjà. Confirmez pour la remplacer ; une copie en sera gardée.")
        ancienne = sauvegarder(config, "avant-restauration")

    cible.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    provisoire = _provisoire(cible.parent)
    try:
        _copier(sauvegarde, provisoire)
        base.migrer(f"sqlite:///{provisoire}")
        _assainir(config, provisoire)
        _copier(provisoire, cible)
    finally:
        _nettoyer(provisoire)
    _controler(cible)
    return ancienne


def _assainir(config: Config, fichier: Path) -> None:
    """Une ancienne base ne rouvre ni session ni lien, et ne ramène aucun compte supprimé."""
    moteur = base.creer_moteur(f"sqlite:///{fichier}")
    try:
        with base.ecriture(moteur) as c:
            for table in (t.session, t.lien_acces, t.tentative):
                c.execute(table.delete())
            if config.supprimes.exists():
                for ident in config.supprimes.read_text().split():
                    c.execute(t.utilisateur.delete().where(t.utilisateur.c.id == ident))
    finally:
        moteur.dispose()


def mettre_a_jour(config: Config) -> Path | None:
    """Amène la base à la version du code, après une sauvegarde si elle existait déjà."""
    url = sa.make_url(config.url_base)
    copie = None
    if url.get_backend_name() == "sqlite" and Path(url.database).exists():
        moteur = base.creer_moteur(config.url_base)
        try:
            actuelle = base.version_actuelle(moteur)
        finally:
            moteur.dispose()
        if actuelle == base.version_attendue():
            return None
        if actuelle:
            copie = sauvegarder(config, "avant-migration")
    base.migrer(config.url_base)
    return copie
