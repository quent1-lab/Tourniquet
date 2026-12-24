"""Planning : rythmes du programme, partiels, périodes et rythmes choisis par chacun."""

import uuid

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"

# Copie des valeurs du jour : une migration ne dépend pas du code, qui changera.
RYTHMES = [
    ("aucun", "Aucun", 0),
    ("moitie", "Moitié", 15),
    ("normal", "Normal", 30),
    ("renforce", "Renforcé", 45),
]


def _vers(table: str, colonne: str, cible: str, ondelete: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [colonne], [f"{cible}.id"], name=op.f(f"fk_{table}_{colonne}"), ondelete=ondelete
    )


def upgrade() -> None:
    instant = sa.DateTime(timezone=True)
    rythme = op.create_table(
        "rythme",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("programme_id", sa.String(36), nullable=False),
        sa.Column("cle", sa.String(30), nullable=False),
        sa.Column("nom", sa.String(60), nullable=False),
        sa.Column("par_semaine", sa.Integer, nullable=False),
        sa.Column("ordre", sa.Integer, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_rythme")),
        _vers("rythme", "programme_id", "programme", "RESTRICT"),
        sa.UniqueConstraint("programme_id", "cle", name=op.f("uq_rythme_programme_id_cle")),
        sa.CheckConstraint("par_semaine >= 0", name=op.f("ck_rythme_par_semaine")),
    )
    programmes = op.get_bind().scalars(sa.text("SELECT id FROM programme")).all()
    lignes = [
        {
            "id": str(uuid.uuid4()),
            "programme_id": p,
            "cle": cle,
            "nom": nom,
            "par_semaine": items,
            "ordre": ordre,
        }
        for p in programmes
        for ordre, (cle, nom, items) in enumerate(RYTHMES)
    ]
    if lignes:
        op.bulk_insert(rythme, lignes)
    op.create_table(
        "partiel",
        sa.Column("id", sa.Integer, nullable=False, autoincrement=True),
        sa.Column("utilisateur_id", sa.String(36), nullable=False),
        sa.Column("nom", sa.String(60), nullable=False),
        sa.Column("jour", sa.Date, nullable=False),
        sa.Column("supprime_le", instant),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_partiel")),
        _vers("partiel", "utilisateur_id", "utilisateur", "CASCADE"),
        sqlite_autoincrement=True,
    )
    op.create_index(op.f("ix_partiel_utilisateur_id"), "partiel", ["utilisateur_id"])
    op.create_table(
        "partiel_module",
        sa.Column("partiel_id", sa.Integer, nullable=False),
        sa.Column("module_id", sa.String(36), nullable=False),
        sa.Column("tours", sa.Integer, nullable=False),
        sa.PrimaryKeyConstraint("partiel_id", "module_id", name=op.f("pk_partiel_module")),
        _vers("partiel_module", "partiel_id", "partiel", "CASCADE"),
        _vers("partiel_module", "module_id", "module", "RESTRICT"),
        sa.CheckConstraint("tours > 0", name=op.f("ck_partiel_module_tours")),
    )
    op.create_table(
        "periode",
        sa.Column("id", sa.Integer, nullable=False, autoincrement=True),
        sa.Column("utilisateur_id", sa.String(36), nullable=False),
        sa.Column("type", sa.String(20), nullable=False),
        sa.Column("debut", sa.Date, nullable=False),
        sa.Column("fin", sa.Date, nullable=False),
        sa.Column("rythme_id", sa.String(36), nullable=False),
        sa.Column("supprime_le", instant),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_periode")),
        _vers("periode", "utilisateur_id", "utilisateur", "CASCADE"),
        _vers("periode", "rythme_id", "rythme", "RESTRICT"),
        sa.CheckConstraint("fin >= debut", name=op.f("ck_periode_dates")),
        sqlite_autoincrement=True,
    )
    op.create_index(op.f("ix_periode_utilisateur_id"), "periode", ["utilisateur_id"])
    op.create_table(
        "rythme_choisi",
        sa.Column("utilisateur_id", sa.String(36), nullable=False),
        sa.Column("rythme_id", sa.String(36), nullable=False),
        sa.Column("par_semaine", sa.Integer, nullable=False),
        sa.PrimaryKeyConstraint("utilisateur_id", "rythme_id", name=op.f("pk_rythme_choisi")),
        _vers("rythme_choisi", "utilisateur_id", "utilisateur", "CASCADE"),
        _vers("rythme_choisi", "rythme_id", "rythme", "RESTRICT"),
        sa.CheckConstraint("par_semaine > 0", name=op.f("ck_rythme_choisi_par_semaine")),
    )
