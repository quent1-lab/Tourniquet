"""ECOS : des situations de départ (SDD) à côté des items, avec leurs propres étapes."""

import uuid

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"

ETAPES = (("ecos_fiche", "Fiche", 4), ("ecos_qcm", "QCM", 4), ("ecos_entrainement", "Entraînement", 2))
MODULE_SELON_TYPE = "(type = 'item' AND module_id IS NOT NULL) OR (type = 'sdd' AND module_id IS NULL)"


def upgrade() -> None:
    op.add_column("etape", sa.Column("type", sa.String(10)))
    op.execute("UPDATE etape SET type = 'item'")
    op.add_column("ligne", sa.Column("type", sa.String(10)))
    op.execute("UPDATE ligne SET type = 'item'")
    with op.batch_alter_table("etape") as etape:
        etape.alter_column("type", existing_type=sa.String(10), nullable=False)
        etape.create_check_constraint(op.f("ck_etape_type"), "type IN ('item', 'sdd')")
    with op.batch_alter_table("ligne") as ligne:
        ligne.alter_column("type", existing_type=sa.String(10), nullable=False)
        ligne.alter_column("module_id", existing_type=sa.String(36), nullable=True)
        ligne.create_check_constraint(op.f("ck_ligne_type"), MODULE_SELON_TYPE)

    op.create_table(
        "ligne_module",
        sa.Column("ligne_id", sa.String(36), nullable=False),
        sa.Column("module_id", sa.String(36), nullable=False),
        sa.Column("programme_id", sa.String(36), nullable=False),
        sa.Column("ordre", sa.Integer, nullable=False),
        sa.PrimaryKeyConstraint("ligne_id", "module_id", name=op.f("pk_ligne_module")),
        sa.ForeignKeyConstraint(
            ["ligne_id", "programme_id"],
            ["ligne.id", "ligne.programme_id"],
            name=op.f("fk_ligne_module_ligne_id_programme_id"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["module_id", "programme_id"],
            ["module.id", "module.programme_id"],
            name=op.f("fk_ligne_module_module_id_programme_id"),
            ondelete="RESTRICT",
        ),
    )
    op.create_index(op.f("ix_ligne_module_module_id"), "ligne_module", ["module_id"])

    c = op.get_bind()
    for programme in c.scalars(sa.text("SELECT id FROM programme")).all():
        for ordre, (cle, nom, passages) in enumerate(ETAPES):
            c.execute(
                sa.text(
                    "INSERT INTO etape (id, programme_id, cle, nom, ordre, passages, type)"
                    " VALUES (:id, :programme, :cle, :nom, :ordre, :passages, 'sdd')"
                ),
                {
                    "id": str(uuid.uuid4()),
                    "programme": programme,
                    "cle": cle,
                    "nom": nom,
                    "ordre": ordre,
                    "passages": passages,
                },
            )
