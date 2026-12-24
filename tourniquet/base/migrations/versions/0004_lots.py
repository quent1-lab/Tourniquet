"""Ajouts groupés, annulables d'un coup, et écran de départ."""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"


def upgrade() -> None:
    instant = sa.DateTime(timezone=True)
    op.add_column("utilisateur", sa.Column("depart_le", instant))
    # Les comptes déjà ouverts ont commencé : l'écran de départ ne s'impose pas à eux.
    op.execute("UPDATE utilisateur SET depart_le = cree_le")
    op.create_table(
        "lot",
        sa.Column("id", sa.Integer, nullable=False, autoincrement=True),
        sa.Column("utilisateur_id", sa.String(36), nullable=False),
        sa.Column("cree_le", instant, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lot")),
        sa.ForeignKeyConstraint(
            ["utilisateur_id"], ["utilisateur.id"], name=op.f("fk_lot_utilisateur_id"), ondelete="CASCADE"
        ),
        sqlite_autoincrement=True,
    )
    op.create_index(op.f("ix_lot_utilisateur_id"), "lot", ["utilisateur_id"])
    for table in ("realisation", "maitrise"):
        with op.batch_alter_table(table) as lot:
            lot.add_column(sa.Column("lot_id", sa.Integer))
            lot.create_foreign_key(op.f(f"fk_{table}_lot_id"), "lot", ["lot_id"], ["id"], ondelete="SET NULL")
            lot.create_index(op.f(f"ix_{table}_lot_id"), ["lot_id"])
