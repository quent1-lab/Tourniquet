"""Sauvegarde, restauration et mise à jour de la base SQLite.

Pour PostgreSQL, ces opérations reviennent à ses propres outils (pg_dump, pg_restore).
"""

import logging
import os
import sqlite3
import tempfile
import threading
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

import sqlalchemy as sa
from alembic.script import ScriptDirectory

from tourniquet import base
from tourniquet.base import schema as t
from tourniquet.config import Config
from tourniquet.erreurs import Conflit, Introuvable, Invalide

GARDER = 30  # sauvegardes gardées par motif
TOUTES = timedelta(days=1)  # copies continues : toutes sur cette durée, puis la dernière de chaque jour
JOURS = 30
journal = logging.getLogger("tourniquet.sauvegarde")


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
            # Le site n'en crée aucun : un déclencheur agirait pendant la restauration.
            if b.execute("SELECT 1 FROM sqlite_master WHERE type IN ('trigger', 'view')").fetchone():
                raise Invalide("La sauvegarde contient des éléments étrangers au site.")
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


def copier_vers(config: Config, cible: Path) -> None:
    """Copie la base dans un seul fichier, contrôlé."""
    source = _fichier(config)
    if not source.exists():
        raise Introuvable("Aucune base à sauvegarder.")
    _copier(source, cible)
    with closing(sqlite3.connect(cible)) as b:
        b.execute("PRAGMA journal_mode = DELETE")  # un seul fichier, facile à déplacer
    _controler(cible)


def sauvegarder(config: Config, motif: str = "manuelle", garder: int = GARDER) -> Path:
    if not _fichier(config).exists():
        raise Introuvable("Aucune base à sauvegarder.")
    dossier = config.sauvegardes
    dossier.mkdir(parents=True, exist_ok=True, mode=0o700)
    provisoire = _provisoire(dossier)
    try:
        copier_vers(config, provisoire)
        cible = dossier / f"{datetime.now(UTC):%Y%m%dT%H%M%S%f}Z-{motif}.db"
        provisoire.replace(cible)
    finally:
        _nettoyer(provisoire)
    # Seules les sauvegardes du même motif tournent : les quotidiennes n'effacent pas les autres.
    for ancienne in sorted(dossier.glob(f"*Z-{motif}.db"))[:-garder]:
        ancienne.unlink()
    return cible


def noter_copie(config: Config) -> datetime:
    """Une sauvegarde vient d'être rangée sur une autre machine."""
    le = datetime.now(UTC)
    config.dossier.mkdir(parents=True, exist_ok=True, mode=0o700)
    provisoire = config.copie_externe.with_suffix(".tmp")
    provisoire.write_text(le.isoformat())
    provisoire.replace(config.copie_externe)
    return le


def derniere_copie(config: Config) -> datetime | None:
    try:
        return datetime.fromisoformat(config.copie_externe.read_text().strip()).astimezone(UTC)
    except (FileNotFoundError, ValueError):
        return None  # illisible vaut absente : mieux vaut une fausse alerte qu'un silence


def trier(dossier: Path, maintenant: datetime) -> None:
    """Allège les copies automatiques, sauf la plus récente ; celles faites à la main restent.

    Continues : toutes celles du jour, puis une par jour. Aucune ne dépasse un mois : un compte supprimé
    ne survit pas plus longtemps dans les sauvegardes.
    """

    def date_de(fichier: Path) -> datetime:
        return datetime.strptime(fichier.name.split("-")[0], "%Y%m%dT%H%M%S%fZ").replace(tzinfo=UTC)

    for fichier in dossier.glob("*Z-avant-*.db"):
        if maintenant - date_de(fichier) > timedelta(days=JOURS):
            fichier.unlink()
    gardees = set()
    for rang, fichier in enumerate(sorted(dossier.glob("*Z-continue.db"), reverse=True)):
        le = date_de(fichier)
        gardee = rang == 0
        recente = maintenant - le < TOUTES
        if not gardee and not recente and (le.date() in gardees or maintenant - le > timedelta(days=JOURS)):
            fichier.unlink()
        gardees.add(le.date())


class Continue:
    """Copie la base à intervalle régulier, quand elle a changé, pendant que le site tourne."""

    def __init__(self, config: Config):
        self.config = config
        self._arret = threading.Event()
        self._fil: threading.Thread | None = None
        self._version: int | None = None

    def demarrer(self) -> None:
        url = sa.make_url(self.config.url_base)
        if self.config.sauvegarde_minutes > 0 and url.get_backend_name() == "sqlite":
            self._fil = threading.Thread(target=self._tourner, name="sauvegarde", daemon=True)
            self._fil.start()

    def arreter(self) -> None:
        self._arret.set()
        if self._fil:
            self._fil.join(timeout=30)

    def _tourner(self) -> None:
        # `data_version` change dès qu'une autre connexion écrit : rien à copier sinon.
        with closing(sqlite3.connect(_fichier(self.config), timeout=30, isolation_level=None)) as temoin:
            while True:
                fini = self._arret.is_set()
                try:
                    self._passer(temoin)
                except Exception:
                    journal.exception("Sauvegarde continue en échec ; nouvel essai au prochain passage.")
                if fini:  # une dernière copie à l'arrêt, puis on s'en va
                    return
                self._arret.wait(self.config.sauvegarde_minutes * 60)

    def _passer(self, temoin: sqlite3.Connection) -> None:
        version = temoin.execute("PRAGMA data_version").fetchone()[0]
        if version != self._version:
            sauvegarder(self.config, "continue", garder=10_000)
            self._version = version
        trier(self.config.sauvegardes, datetime.now(UTC))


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
    """Une ancienne base ne rouvre ni session, ni accès, ni lien, et ne ramène aucun compte supprimé."""
    moteur = base.creer_moteur(f"sqlite:///{fichier}")
    try:
        with base.ecriture(moteur) as c:
            for table in (t.session, t.acces, t.lien_acces, t.tentative):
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
