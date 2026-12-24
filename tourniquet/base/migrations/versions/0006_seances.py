"""Séances : les items qu'une personne prévoit de revoir un jour donné."""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"


def upgrade() -> None:
    op.create_table(
        "seance",
        sa.Column("id", sa.Integer, nullable=False, autoincrement=True),
        sa.Column("utilisateur_id", sa.String(36), nullable=False),
        sa.Column("titre", sa.String(60), nullable=False),
        sa.Column("jour", sa.Date, nullable=False),
        sa.Column("etape_id", sa.String(36)),
        sa.Column("supprime_le", sa.DateTime(timezone=True)),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_seance")),
        sa.ForeignKeyConstraint(
            ["utilisateur_id"], ["utilisateur.id"], name=op.f("fk_seance_utilisateur_id"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["etape_id"], ["etape.id"], name=op.f("fk_seance_etape_id"), ondelete="RESTRICT"
        ),
        sqlite_autoincrement=True,
    )
    op.create_index(op.f("ix_seance_utilisateur_id"), "seance", ["utilisateur_id"])
    op.create_table(
        "seance_ligne",
        sa.Column("seance_id", sa.Integer, nullable=False),
        sa.Column("ligne_id", sa.String(36), nullable=False),
        sa.Column("rang", sa.Integer, nullable=False),
        sa.PrimaryKeyConstraint("seance_id", "ligne_id", name=op.f("pk_seance_ligne")),
        sa.ForeignKeyConstraint(
            ["seance_id"], ["seance.id"], name=op.f("fk_seance_ligne_seance_id"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["ligne_id"], ["ligne.id"], name=op.f("fk_seance_ligne_ligne_id"), ondelete="RESTRICT"
        ),
    )
