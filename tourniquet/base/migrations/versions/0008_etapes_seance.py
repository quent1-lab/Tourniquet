"""Une séance peut porter sur plusieurs étapes ; un partiel peut dire quand ses révisions commencent."""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"


def upgrade() -> None:
    op.create_table(
        "seance_etape",
        sa.Column("seance_id", sa.Integer, nullable=False),
        sa.Column("etape_id", sa.String(36), nullable=False),
        sa.PrimaryKeyConstraint("seance_id", "etape_id", name=op.f("pk_seance_etape")),
        sa.ForeignKeyConstraint(
            ["seance_id"], ["seance.id"], name=op.f("fk_seance_etape_seance_id"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["etape_id"], ["etape.id"], name=op.f("fk_seance_etape_etape_id"), ondelete="RESTRICT"
        ),
    )
    op.execute(
        "INSERT INTO seance_etape (seance_id, etape_id) "
        "SELECT id, etape_id FROM seance WHERE etape_id IS NOT NULL"
    )
    # SQLite recrée la table : il faut lui redire de numéroter sans réemploi.
    with op.batch_alter_table("seance", table_kwargs={"sqlite_autoincrement": True}) as seance:
        seance.drop_constraint(op.f("fk_seance_etape_id"), type_="foreignkey")
        seance.drop_column("etape_id")
    op.add_column("partiel", sa.Column("debut", sa.Date))
