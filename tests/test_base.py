import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import UTC, datetime, timedelta

import pytest
import sqlalchemy as sa
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from alembic.operations import Operations
from conftest import AUTRE_BASE, MDP, SYSTEME

from tourniquet import base, sauvegarde
from tourniquet.base import schema as t
from tourniquet.comptes import service as comptes
from tourniquet.erreurs import Conflit, Invalide
from tourniquet.programme import service as programmes

propre_a_sqlite = pytest.mark.skipif(bool(AUTRE_BASE), reason="propre à SQLite")


def contenu(moteur, sauf=()):
    with base.lecture(moteur) as c:
        return {
            nom: sorted(map(repr, c.execute(sa.select(table))))
            for nom, table in t.metadata.tables.items()
            if nom not in sauf
        }


def test_les_migrations_donnent_le_schema(moteur):
    with moteur.connect() as c:
        assert compare_metadata(MigrationContext.configure(c), t.metadata) == []


@propre_a_sqlite
def test_recreer_une_table_n_efface_rien(moteur, config, admin, monkeypatch):
    """Une migration qui recrée `utilisateur` effacerait les sessions en cascade."""
    comptes.connecter(moteur, "admin@exemple.fr", MDP, "ip")
    avant = contenu(moteur)
    assert avant["session"]

    def recreer(alembic, _cible):
        op = Operations(MigrationContext.configure(alembic.attributes["connexion"]))
        for nom in ("utilisateur", "ligne"):
            with op.batch_alter_table(nom, recreate="always") as lot:
                lot.alter_column("id", existing_type=sa.String(36), type_=sa.String(40))

    monkeypatch.setattr(base.command, "upgrade", recreer)
    base.migrer(config.url_base)
    assert contenu(moteur) == avant


@propre_a_sqlite
def test_migration_en_echec_ne_laisse_rien(moteur, config, admin, monkeypatch):
    avant = contenu(moteur)

    def casser(alembic, _cible):
        alembic.attributes["connexion"].execute(t.programme.delete())

    monkeypatch.setattr(base.command, "upgrade", casser)
    with pytest.raises(RuntimeError, match="références rompues"):
        base.migrer(config.url_base)
    assert contenu(moteur) == avant


def test_cles_etrangeres_actives(moteur, programme):
    with pytest.raises(sa.exc.IntegrityError), base.ecriture(moteur) as c:
        c.execute(t.programme.delete())


@propre_a_sqlite
def test_sauvegarde_puis_restauration(moteur, config, admin, fichier):
    comptes.connecter(moteur, "admin@exemple.fr", MDP, "ip")
    volatiles = ("session", "lien_acces", "tentative")
    avant = contenu(moteur, volatiles)
    copie = sauvegarde.sauvegarder(config)
    with base.ecriture(moteur) as c:
        c.execute(t.utilisateur.delete())
        c.execute(t.ligne_college.delete())
    with pytest.raises(Conflit):
        sauvegarde.restaurer(config, copie)
    ancienne = sauvegarde.restaurer(config, copie, forcer=True)
    assert ancienne.exists()
    assert contenu(moteur, volatiles) == avant  # la connexion déjà ouverte voit la base restaurée
    assert not any(contenu(moteur)[nom] for nom in volatiles)
    assert not list(config.dossier.glob("**/.en-cours-*"))


@propre_a_sqlite
def test_restauration_sur_base_vide(moteur, config, admin, tmp_path):
    from tourniquet.config import Config

    copie = sauvegarde.sauvegarder(config)
    neuve = Config(dossier=tmp_path / "neuf")
    assert sauvegarde.restaurer(neuve, copie) is None
    m = base.creer_moteur(neuve.url_base)
    assert contenu(m) == contenu(moteur)
    m.dispose()


@propre_a_sqlite
def test_compte_supprime_ne_revient_pas(moteur, config, admin, programme):
    with base.ecriture(moteur) as c:
        comptes.creer_admin(c, SYSTEME, "autre@exemple.fr", "Autre", MDP, programme)
    copie = sauvegarde.sauvegarder(config)
    with base.ecriture(moteur) as c:
        comptes.supprimer(c, SYSTEME, "autre@exemple.fr", config.supprimes)
    sauvegarde.restaurer(config, copie, forcer=True)
    with base.lecture(moteur) as c:
        assert c.scalars(sa.select(t.utilisateur.c.email)).all() == ["admin@exemple.fr"]


@propre_a_sqlite
def test_sauvegarde_abimee_refusee(moteur, config, tmp_path):
    faux = tmp_path / "faux.db"
    faux.write_bytes(b"pas une base" * 100)
    with pytest.raises(Invalide):
        sauvegarde.restaurer(config, faux, forcer=True)


@propre_a_sqlite
def test_rotation_par_motif(moteur, config):
    sauvegarde.sauvegarder(config, "avant-migration")
    for _ in range(4):
        sauvegarde.sauvegarder(config, garder=2)
    noms = [f.name for f in config.sauvegardes.iterdir()]
    assert len([n for n in noms if n.endswith("-manuelle.db")]) == 2
    assert len([n for n in noms if n.endswith("-avant-migration.db")]) == 1


@propre_a_sqlite
def test_mise_a_jour(config):
    assert sauvegarde.mettre_a_jour(config) is None
    m = base.creer_moteur(config.url_base)
    assert base.version_actuelle(m) == base.version_attendue()
    m.dispose()
    assert sauvegarde.mettre_a_jour(config) is None and not config.sauvegardes.exists()


@propre_a_sqlite
def test_migration_0002_garde_les_donnees(config):
    """Une base du lot 1 remplie : deux programmes, un collège en double, un compte, une invitation."""
    import json

    base.migrer(config.url_base, "0001")
    m = base.creer_moteur(config.url_base)
    le = "2026-01-01 00:00:00.000000"
    reglages = {
        "passages": 5,
        "sessions": 2,
        "bareme": 20,
        "lisa": "https://x/",
        "annees": ["2024-2025"],
        "etapes": [{"cle": "fiche", "nom": "Ma fiche"}, {"cle": "qcm", "nom": "QCM"}],
        "niveaux": [{"cle": "a_revoir", "nom": "À revoir"}, {"cle": "acquis", "nom": "Acquis"}],
    }
    with base.ecriture(m) as c:

        def ajouter(table, *valeurs):
            c.exec_driver_sql(f"INSERT INTO {table} VALUES ({','.join('?' * len(valeurs))})", valeurs)

        ajouter("faculte", "f", "F")
        for p in ("p1", "p2"):
            ajouter("programme", p, "f", p, json.dumps(reglages), le)
            ajouter("semestre", f"s{p}", p, "s", "S", 1, "{}", None)
            ajouter("module", f"m{p}", p, f"s{p}", "M01", 1, "M", 1, 0, "base", "{}", None)
            ajouter("ligne", f"l{p}", p, f"m{p}", "c", 1, 1, "Item", None, None, "{}", None)
            ajouter("college", f"c{p}", p, "Pédiatrie")
            ajouter("ligne_college", f"l{p}", f"c{p}", p, 0)
        ajouter("utilisateur", "u", "a@b.fr", "A", "x", "admin", "p1", 1, le)
        ajouter("session", "e", "u", le, le)
        ajouter("lien_acces", "i", "invitation", "z@b.fr", "membre", "p1", None, le, le, None)
        ajouter("lien_acces", "j", "mot_de_passe", "a@b.fr", None, None, "u", le, le, None)
    m.dispose()
    base.migrer(config.url_base)
    m = base.creer_moteur(config.url_base)
    with base.lecture(m) as c:
        assert compare_metadata(MigrationContext.configure(c), t.metadata) == []
        noms = sa.select(t.ligne_college.c.ligne_id, t.college.c.nom).join(t.college)
        assert sorted(c.execute(noms).all()) == [("lp1", "Pédiatrie"), ("lp2", "Pédiatrie")]
        assert c.scalar(sa.select(sa.func.count()).select_from(t.college)) == 1
        p = programmes.reglages(c, "p2")
        assert p["etapes"] == [
            e
            | {"passages": 5, "notee": False}
            | ({"a_part": True, "apres": 3} if e["cle"] == "dp" else {"a_part": False, "apres": None})
            for e in reglages["etapes"]
        ]
        assert p["annees"] == reglages["annees"]
        assert p["niveaux"][1] == {"cle": "acquis", "nom": "Acquis", "couleur": "#6fc29a"}
        assert c.scalars(sa.select(t.session.c.utilisateur_id)).all() == ["u"]
        assert c.scalars(sa.select(t.lien_acces.c.empreinte)).all() == ["i"]
    m.dispose()


@propre_a_sqlite
def test_migration_0009_repartit_les_tours(config):
    """Le nombre commun et celui de chacun passent sur chaque étape, même masquée ; le reste ne bouge pas."""
    base.migrer(config.url_base, "0008")
    m = base.creer_moteur(config.url_base)
    le = "2026-01-01 00:00:00.000000"
    with base.ecriture(m) as c:

        def ajouter(table, **valeurs):
            noms = ",".join(valeurs)
            points = ",".join("?" * len(valeurs))
            c.exec_driver_sql(f"INSERT INTO {table} ({noms}) VALUES ({points})", tuple(valeurs.values()))

        ajouter("faculte", id="f", nom="F")
        for p, n in (("p1", 4), ("p2", 3)):
            communs = {"sessions": 2, "bareme": 20, "lisa": "https://x/", "cree_le": le}
            ajouter("programme", id=p, faculte_id="f", nom=p, passages=n, **communs)
            for rang, cle in enumerate(("fiche", "dp")):
                ajouter("etape", id=f"{p}{cle}", programme_id=p, cle=cle, nom=cle, ordre=rang)
            ajouter("semestre", id=f"s{p}", programme_id=p, code="s", nom="S", ordre=1, importe="{}")
            commun = {"programme_id": p, "ordre": 1, "importe": "{}"}
            ajouter(
                "module", id=f"m{p}", semestre_id=f"s{p}", code="M", nom="M", teinte=0, ton="base", **commun
            )
            ajouter("ligne", id=f"l{p}", module_id=f"m{p}", code_import="c", libelle="Item", **commun)
        for u, p in (("a", "p1"), ("b", "p1"), ("c", "p2")):
            compte = {"mot_de_passe": "x", "role": "membre", "actif": 1, "cree_le": le}
            ajouter("utilisateur", id=u, email=f"{u}@b.fr", nom=u, programme_id=p, **compte)
            fait = {"ligne_id": f"l{p}", "etape_id": f"{p}fiche", "passage": 1, "cree_le": le}
            ajouter("realisation", utilisateur_id=u, **fait)
        ajouter("etape_masquee", utilisateur_id="a", etape_id="p1dp")
        ajouter("reglage", utilisateur_id="a", programme_id="p1", passages=6, sessions=3)
        ajouter("reglage", utilisateur_id="b", programme_id="p1", sessions=1)
    m.dispose()
    base.migrer(config.url_base)
    m = base.creer_moteur(config.url_base)
    with base.lecture(m) as c:
        assert compare_metadata(MigrationContext.configure(c), t.metadata) == []
        e, g = t.etape.c, t.etape_reglee.c
        assert dict(c.execute(sa.select(e.id, e.passages).where(e.type == "item")).all()) == {
            "p1fiche": 4, "p1dp": 1, "p2fiche": 3, "p2dp": 3,
        }  # fmt: skip
        regles = c.execute(sa.select(g.utilisateur_id, g.etape_id, g.passages).order_by(g.etape_id)).all()
        assert regles == [("a", "p1dp", 6), ("a", "p1fiche", 6)]
        r = t.reglage.c
        assert c.execute(sa.select(r.utilisateur_id, r.sessions).order_by(r.utilisateur_id)).all() == [
            ("a", 3),
            ("b", 1),
        ]
        assert c.scalar(sa.select(sa.func.count()).select_from(t.realisation)) == 3
        assert c.scalars(sa.select(t.etape_masquee.c.etape_id)).all() == ["p1dp"]
    # Les contraintes refaites tiennent toujours.
    for ordre in (
        "UPDATE programme SET sessions = 0",
        "UPDATE reglage SET sessions = 0",
        "UPDATE etape SET passages = 0",
    ):
        with pytest.raises(sa.exc.IntegrityError), base.ecriture(m) as c:
            c.exec_driver_sql(ordre)
    m.dispose()


@propre_a_sqlite
def test_copie_continue_seulement_si_la_base_change(moteur, config, programme):
    from contextlib import closing

    copies = sauvegarde.Continue(config)

    def nombre():
        return len(list(config.sauvegardes.glob("*-continue.db")))

    with closing(sqlite3.connect(config.dossier / "tourniquet.db")) as temoin:
        copies._passer(temoin)
        copies._passer(temoin)
        assert nombre() == 1
        with base.ecriture(moteur) as c:
            c.execute(t.programme.update().values(nom="Autre nom"))
        copies._passer(temoin)
        assert nombre() == 2


@propre_a_sqlite
def test_copie_a_l_arret_du_site(moteur, config, admin):
    from dataclasses import replace

    from fastapi.testclient import TestClient

    from tourniquet.web import creer_app

    with TestClient(creer_app(replace(config, sauvegarde_minutes=60))):
        with base.ecriture(moteur) as c:
            c.execute(t.utilisateur.update().values(nom="Juste avant l'arrêt"))
    derniere = max(config.sauvegardes.glob("*-continue.db"))
    with sqlite3.connect(derniere) as b:
        assert b.execute("SELECT nom FROM utilisateur").fetchone()[0] == "Juste avant l'arrêt"


def test_tri_des_copies(tmp_path):
    maintenant = datetime(2026, 6, 30, 12, tzinfo=UTC)
    for heures in range(0, 24 * 40, 6):
        (tmp_path / f"{maintenant - timedelta(hours=heures):%Y%m%dT%H%M%S%f}Z-continue.db").touch()
    (tmp_path / "20200101T000000000000Z-manuelle.db").touch()
    sauvegarde.trier(tmp_path, maintenant)
    noms = sorted(f.name for f in tmp_path.glob("*-continue.db"))
    assert len([n for n in noms if n >= "20260629T1201"]) == 4  # tout le dernier jour
    jours = [n[:8] for n in noms if n < "20260629T12"]
    assert len(jours) == len(set(jours)) == 29  # puis une par jour
    assert (tmp_path / "20200101T000000000000Z-manuelle.db").exists()


@propre_a_sqlite
def test_les_ecritures_font_la_queue(moteur):
    """Sans la patience de SQLite, seule la file du processus évite « database is locked »."""

    @sa.event.listens_for(moteur, "connect")
    def _sans_patience(brute, _):
        brute.execute("PRAGMA busy_timeout = 0")

    moteur.dispose()

    def ecrire(i):
        with base.ecriture(moteur) as c:
            c.execute(t.faculte.insert().values(id=f"f{i}", nom=f"Faculté {i}"))
            time.sleep(0.02)

    with ThreadPoolExecutor(8) as fils:
        list(fils.map(ecrire, range(8)))
    with base.lecture(moteur) as c:
        assert c.execute(sa.select(sa.func.count()).select_from(t.faculte)).scalar() == 8


@propre_a_sqlite
def test_migration_0008_garde_les_seances(moteur, config, admin, programme):
    """Chaque séance garde ses items et son étape."""
    from alembic import command

    with base.lecture(moteur) as c:
        item = c.scalar(sa.select(t.ligne.c.id).limit(1))
        etape = c.scalar(sa.select(t.etape.c.id).where(t.etape.c.cle == "qcm"))
    fichier = config.dossier / "ancienne.db"
    url = f"sqlite:///{fichier}"
    base.migrer(url, "0007")
    m = base.creer_moteur(url, cles_etrangeres=False)
    with base.ecriture(m) as c:
        for ident, e in ((1, etape), (2, None)):
            c.exec_driver_sql(
                "INSERT INTO seance (id, utilisateur_id, titre, jour, etape_id) "
                "VALUES (?, 'u', 'S', '2026-01-05', ?)",
                (ident, e),
            )
            c.exec_driver_sql("INSERT INTO seance_ligne VALUES (?, ?, 0)", (ident, item))
        command.upgrade(base._alembic(c), "0008")
        assert c.execute(sa.select(t.seance_etape)).all() == [(1, etape)]
        assert c.scalar(sa.select(sa.func.count()).select_from(t.seance_ligne)) == 2
        assert "AUTOINCREMENT" in c.scalar(sa.text("SELECT sql FROM sqlite_master WHERE name = 'seance'"))
    m.dispose()


def test_une_sauvegarde_avec_un_declencheur_est_refusee(moteur, config, admin):
    copie = sauvegarde.sauvegarder(config)
    with closing(sqlite3.connect(copie)) as b:
        b.execute("CREATE TRIGGER intrus AFTER DELETE ON session BEGIN SELECT 1; END")
        b.commit()
    with pytest.raises(Invalide):
        sauvegarde.restaurer(config, copie, forcer=True)
