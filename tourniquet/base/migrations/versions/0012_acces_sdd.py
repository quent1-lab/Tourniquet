"""Accès d'un assistant : un droit à part pour importer les SDD. Aucun accès déjà donné ne le reçoit."""

import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"


def upgrade() -> None:
    op.add_column("acces", sa.Column("sdd", sa.Boolean, nullable=False, server_default=sa.false()))
