"""Accès donnés à un assistant, et séances qu'il a préparées."""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"


def upgrade() -> None:
    op.create_table(
        "acces",
        sa.Column("id", sa.Integer, nullable=False, autoincrement=True),
        sa.Column("utilisateur_id", sa.String(36), nullable=False),
        sa.Column("empreinte", sa.String(64), nullable=False),
        sa.Column("nom", sa.String(60), nullable=False),
        sa.Column("droits", sa.String(20), nullable=False),
        sa.Column("textes", sa.Boolean, nullable=False),
        sa.Column("cree_le", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expire_le", sa.DateTime(timezone=True), nullable=False),
        sa.Column("utilise_le", sa.DateTime(timezone=True)),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_acces")),
        sa.UniqueConstraint("empreinte", name=op.f("uq_acces_empreinte")),
        sa.ForeignKeyConstraint(
            ["utilisateur_id"], ["utilisateur.id"], name=op.f("fk_acces_utilisateur_id"), ondelete="CASCADE"
        ),
        sa.CheckConstraint("droits IN ('lire', 'preparer', 'cocher')", name=op.f("ck_acces_droits")),
        sqlite_autoincrement=True,
    )
    op.create_index(op.f("ix_acces_utilisateur_id"), "acces", ["utilisateur_id"])
    op.add_column("seance", sa.Column("par_assistant", sa.Boolean, nullable=False, server_default=sa.false()))
