"""Les DP et les entraînements se comptent à part des tours. Un DP par item, sauf choix contraire."""

import sqlalchemy as sa
from alembic import op

revision = "0014"
down_revision = "0013"


def upgrade() -> None:
    op.add_column("etape", sa.Column("a_part", sa.Boolean, nullable=False, server_default=sa.false()))
    op.add_column("etape", sa.Column("apres", sa.Integer))
    op.add_column("etape_reglee", sa.Column("apres", sa.Integer))
    a_part = "UPDATE etape SET a_part = :oui WHERE cle IN ('dp', 'ecos_entrainement')"
    op.execute(sa.text(a_part).bindparams(oui=True))
    op.execute("UPDATE etape SET apres = 3 WHERE cle = 'dp'")
    # Seule la valeur de départ change : un nombre choisi par la personne est dans etape_reglee.
    op.execute("UPDATE etape SET passages = 1 WHERE cle = 'dp' AND passages = 4")


def downgrade() -> None:
    op.drop_column("etape_reglee", "apres")
    op.drop_column("etape", "apres")
    op.drop_column("etape", "a_part")
