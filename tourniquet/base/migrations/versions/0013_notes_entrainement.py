"""Une note, facultative, sur chaque tour d'une étape qui en reçoit : l'entraînement des ECOS."""

import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012"

NOTE = "(note IS NULL AND bareme IS NULL) OR (bareme IS NOT NULL AND note >= 0 AND note <= bareme)"


def upgrade() -> None:
    op.add_column("etape", sa.Column("notee", sa.Boolean, nullable=False, server_default=sa.false()))
    op.execute(sa.text("UPDATE etape SET notee = :oui WHERE cle = 'ecos_entrainement'").bindparams(oui=True))
    with op.batch_alter_table("realisation") as realisation:
        realisation.add_column(sa.Column("note", sa.Numeric(5, 2)))
        realisation.add_column(sa.Column("bareme", sa.Integer))
        realisation.create_check_constraint(op.f("ck_realisation_note"), NOTE)
