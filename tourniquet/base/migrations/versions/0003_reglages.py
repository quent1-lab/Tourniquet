"""Réglages personnels : seulement les écarts aux valeurs communes."""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"


def _a_utilisateur(table: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        ["utilisateur_id"], ["utilisateur.id"], name=op.f(f"fk_{table}_utilisateur_id"), ondelete="CASCADE"
    )


def _a_programme(table: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        ["programme_id"], ["programme.id"], name=op.f(f"fk_{table}_programme_id"), ondelete="RESTRICT"
    )


def upgrade() -> None:
    op.add_column("utilisateur", sa.Column("style", sa.String(20)))
    op.create_table(
        "reglage",
        sa.Column("utilisateur_id", sa.String(36), nullable=False),
        sa.Column("programme_id", sa.String(36), nullable=False),
        sa.Column("passages", sa.Integer),
        sa.Column("sessions", sa.Integer),
        sa.Column("semestre_id", sa.String(36)),
        sa.PrimaryKeyConstraint("utilisateur_id", "programme_id", name=op.f("pk_reglage")),
        _a_utilisateur("reglage"),
        _a_programme("reglage"),
        sa.ForeignKeyConstraint(
            ["semestre_id"], ["semestre.id"], name=op.f("fk_reglage_semestre_id"), ondelete="RESTRICT"
        ),
        sa.CheckConstraint("passages > 0 AND sessions > 0", name=op.f("ck_reglage_nombres")),
    )
    op.create_table(
        "etape_masquee",
        sa.Column("utilisateur_id", sa.String(36), nullable=False),
        sa.Column("etape_id", sa.String(36), nullable=False),
        sa.PrimaryKeyConstraint("utilisateur_id", "etape_id", name=op.f("pk_etape_masquee")),
        _a_utilisateur("etape_masquee"),
        sa.ForeignKeyConstraint(
            ["etape_id"], ["etape.id"], name=op.f("fk_etape_masquee_etape_id"), ondelete="RESTRICT"
        ),
    )
    op.create_table(
        "annee_choisie",
        sa.Column("utilisateur_id", sa.String(36), nullable=False),
        sa.Column("programme_id", sa.String(36), nullable=False),
        sa.Column("nom", sa.String(20), nullable=False),
        sa.Column("suivie", sa.Boolean(create_constraint=False), nullable=False),
        sa.PrimaryKeyConstraint("utilisateur_id", "programme_id", "nom", name=op.f("pk_annee_choisie")),
        _a_utilisateur("annee_choisie"),
        _a_programme("annee_choisie"),
    )
