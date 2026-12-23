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
    assert len([n for n in noms if n.endswith("-auto.db")]) == 2
    assert len([n for n in noms if n.endswith("-avant-migration.db")]) == 1


@propre_a_sqlite
def test_mise_a_jour(config):
    assert sauvegarde.mettre_a_jour(config) is None
    m = base.creer_moteur(config.url_base)
    assert base.version_actuelle(m) == base.version_attendue()
    m.dispose()
    assert sauvegarde.mettre_a_jour(config) is None and not config.sauvegardes.exists()
