"""Accès à la base : moteur, transactions, migrations."""

import threading
from contextlib import contextmanager, nullcontext
from pathlib import Path

import sqlalchemy as sa
from alembic import command
from alembic.config import Config as ConfigAlembic
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory

VERROU = 7468  # numéro arbitraire, propre à Tourniquet
# SQLite fait patienter les écritures par essais espacés, sans ordre : sous la charge, certaines attendent
# jusqu'à l'échec. Dans ce processus, elles se suivent donc derrière un verrou.
_TOUR = threading.Lock()
MIGRATIONS = Path(__file__).parent / "migrations"


def creer_moteur(url: str, cles_etrangeres: bool = True) -> sa.Engine:
    # `hide_parameters` : une erreur de la base va au journal, pas les textes qu'on y écrivait.
    adresse = sa.make_url(url)
    if adresse.get_backend_name() != "sqlite":
        moteur = sa.create_engine(adresse, pool_pre_ping=True, hide_parameters=True)

        @sa.event.listens_for(moteur, "begin")
        def _une_ecriture_a_la_fois(connexion):
            # Même garantie que SQLite, sur laquelle comptent les services : lire puis écrire sans concurrent.
            if connexion.get_execution_options().get("ecriture"):
                connexion.execute(sa.select(sa.func.pg_advisory_xact_lock(VERROU)))

        return moteur
    if adresse.database:
        Path(adresse.database).parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    moteur = sa.create_engine(adresse, connect_args={"timeout": 10}, hide_parameters=True)

    @sa.event.listens_for(moteur, "connect")
    def _reglages(brute, _):
        brute.isolation_level = None  # SQLAlchemy ouvre lui-même les transactions, ci-dessous
        brute.execute(f"PRAGMA foreign_keys = {'ON' if cles_etrangeres else 'OFF'}")
        brute.execute("PRAGMA journal_mode = WAL")

    @sa.event.listens_for(moteur, "begin")
    def _debut(connexion):
        # Une écriture réserve la base dès le début : pas d'échec tardif entre deux écritures simultanées.
        immediate = connexion.get_execution_options().get("ecriture")
        connexion.exec_driver_sql("BEGIN IMMEDIATE" if immediate else "BEGIN")

    return moteur


def lecture(moteur: sa.Engine):
    """Transaction de lecture."""
    return moteur.begin()


@contextmanager
def ecriture(moteur: sa.Engine):
    """Transaction d'écriture : tout ou rien, une seule à la fois."""
    with _TOUR if moteur.dialect.name == "sqlite" else nullcontext():
        with moteur.execution_options(ecriture=True).begin() as connexion:
            yield connexion


def _alembic(connexion: sa.Connection | None = None) -> ConfigAlembic:
    config = ConfigAlembic()
    config.set_main_option("script_location", str(MIGRATIONS).replace("%", "%%"))
    config.attributes["connexion"] = connexion
    return config


def version_attendue() -> str:
    return ScriptDirectory.from_config(_alembic()).get_current_head()


def version_actuelle(moteur: sa.Engine) -> str | None:
    with lecture(moteur) as c:
        return MigrationContext.configure(c).get_current_revision()


def migrer(url: str, cible: str = "head") -> None:
    """Amène la base à la version voulue, en une transaction.

    SQLite modifie souvent une table en la recréant. Clés étrangères actives, la suppression de
    l'ancienne table effacerait en cascade ce qui en dépend : elles sont coupées, puis contrôlées.
    """
    moteur = creer_moteur(url, cles_etrangeres=False)
    try:
        with ecriture(moteur) as c:
            command.upgrade(_alembic(c), cible)
            if c.dialect.name == "sqlite":
                orphelins = c.exec_driver_sql("PRAGMA foreign_key_check").fetchall()
                if orphelins:
                    raise RuntimeError(f"migration annulée, références rompues : {orphelins[:5]}")
    finally:
        moteur.dispose()
