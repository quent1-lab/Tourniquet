"""Chaque étape a son nombre de tours, commun au programme puis réglable par personne."""

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"


def upgrade() -> None:
    op.add_column("etape", sa.Column("passages", sa.Integer))
    op.execute(
        "UPDATE etape SET passages = (SELECT passages FROM programme WHERE programme.id = etape.programme_id)"
    )
    with op.batch_alter_table("etape") as etape:
        etape.alter_column("passages", existing_type=sa.Integer, nullable=False)
        etape.create_check_constraint(op.f("ck_etape_passages"), "passages > 0")

    op.create_table(
        "etape_reglee",
        sa.Column("utilisateur_id", sa.String(36), nullable=False),
        sa.Column("etape_id", sa.String(36), nullable=False),
        sa.Column("passages", sa.Integer, nullable=False),
        sa.PrimaryKeyConstraint("utilisateur_id", "etape_id", name=op.f("pk_etape_reglee")),
        sa.ForeignKeyConstraint(
            ["utilisateur_id"],
            ["utilisateur.id"],
            name=op.f("fk_etape_reglee_utilisateur_id"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["etape_id"], ["etape.id"], name=op.f("fk_etape_reglee_etape_id"), ondelete="RESTRICT"
        ),
        sa.CheckConstraint("passages > 0", name=op.f("ck_etape_reglee_passages")),
    )
    # Toutes les étapes, même masquées : elles gardent leur nombre si elles reviennent.
    op.execute(
        "INSERT INTO etape_reglee (utilisateur_id, etape_id, passages) "
        "SELECT r.utilisateur_id, e.id, r.passages FROM reglage r "
        "JOIN etape e ON e.programme_id = r.programme_id WHERE r.passages IS NOT NULL"
    )

    # Les contraintes citent la colonne qui part : elles se refont sans elle.
    for table, contrainte, reste in (
        ("programme", "ck_programme_reglages", "sessions > 0 AND bareme > 0"),
        ("reglage", "ck_reglage_nombres", "sessions > 0"),
    ):
        with op.batch_alter_table(table) as lot:
            lot.drop_constraint(op.f(contrainte), type_="check")
            lot.drop_column("passages")
            lot.create_check_constraint(op.f(contrainte), reste)
