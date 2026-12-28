"""Le jour des ECOS, dans le planning : une date à part des partiels, sans objectif ni rythme."""

import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"


def upgrade() -> None:
    op.create_table(
        "jour_ecos",
        sa.Column("id", sa.Integer, nullable=False, autoincrement=True),
        sa.Column("utilisateur_id", sa.String(36), nullable=False),
        sa.Column("jour", sa.Date, nullable=False),
        sa.Column("supprime_le", sa.DateTime(timezone=True)),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_jour_ecos")),
        sa.ForeignKeyConstraint(
            ["utilisateur_id"],
            ["utilisateur.id"],
            name=op.f("fk_jour_ecos_utilisateur_id"),
            ondelete="CASCADE",
        ),
        sqlite_autoincrement=True,
    )
    op.create_index(op.f("ix_jour_ecos_utilisateur_id"), "jour_ecos", ["utilisateur_id"])
