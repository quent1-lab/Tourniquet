"""Socle : programme et comptes."""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None


def upgrade() -> None:
    op.create_table(
        "faculte",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("nom", sa.String(length=200), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_faculte")),
        sa.UniqueConstraint("nom", name=op.f("uq_faculte_nom")),
    )
    op.create_table(
        "tentative",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("cle", sa.String(length=64), nullable=False),
        sa.Column("le", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tentative")),
    )
    op.create_index(op.f("ix_tentative_cle_tentative_le"), "tentative", ["cle", "le"], unique=False)
    op.create_table(
        "programme",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("faculte_id", sa.String(length=36), nullable=False),
        sa.Column("nom", sa.String(length=200), nullable=False),
        sa.Column("reglages", sa.JSON(), nullable=False),
        sa.Column("cree_le", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["faculte_id"], ["faculte.id"], name=op.f("fk_programme_faculte_id"), ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_programme")),
        sa.UniqueConstraint("faculte_id", "nom", name=op.f("uq_programme_faculte_id_nom")),
    )
    op.create_table(
        "college",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("programme_id", sa.String(length=36), nullable=False),
        sa.Column("nom", sa.String(length=200), nullable=False),
        sa.ForeignKeyConstraint(
            ["programme_id"], ["programme.id"], name=op.f("fk_college_programme_id"), ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_college")),
        sa.UniqueConstraint("id", "programme_id", name=op.f("uq_college_id_programme_id")),
        sa.UniqueConstraint("programme_id", "nom", name=op.f("uq_college_programme_id_nom")),
    )
    op.create_table(
        "semestre",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("programme_id", sa.String(length=36), nullable=False),
        sa.Column("code", sa.String(length=60), nullable=False),
        sa.Column("nom", sa.String(length=200), nullable=False),
        sa.Column("ordre", sa.Integer(), nullable=False),
        sa.Column("importe", sa.JSON(), nullable=False),
        sa.Column("archive_le", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["programme_id"], ["programme.id"], name=op.f("fk_semestre_programme_id"), ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_semestre")),
        sa.UniqueConstraint("id", "programme_id", name=op.f("uq_semestre_id_programme_id")),
        sa.UniqueConstraint("programme_id", "code", name=op.f("uq_semestre_programme_id_code")),
    )
    op.create_table(
        "utilisateur",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("nom", sa.String(length=100), nullable=False),
        sa.Column("mot_de_passe", sa.String(length=200), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("programme_id", sa.String(length=36), nullable=True),
        sa.Column("actif", sa.Boolean(), nullable=False),
        sa.Column("cree_le", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("role IN ('admin', 'membre')", name=op.f("ck_utilisateur_role")),
        sa.ForeignKeyConstraint(
            ["programme_id"], ["programme.id"], name=op.f("fk_utilisateur_programme_id"), ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_utilisateur")),
        sa.UniqueConstraint("email", name=op.f("uq_utilisateur_email")),
    )
    op.create_table(
        "lien_acces",
        sa.Column("empreinte", sa.String(length=64), nullable=False),
        sa.Column("type", sa.String(length=20), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=True),
        sa.Column("programme_id", sa.String(length=36), nullable=True),
        sa.Column("utilisateur_id", sa.String(length=36), nullable=True),
        sa.Column("cree_le", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expire_le", sa.DateTime(timezone=True), nullable=False),
        sa.Column("utilise_le", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "(type = 'invitation' AND role IS NOT NULL AND utilisateur_id IS NULL) OR (type = 'mot_de_passe' AND role IS NULL AND utilisateur_id IS NOT NULL)",  # noqa: E501
            name=op.f("ck_lien_acces_type"),
        ),
        sa.ForeignKeyConstraint(
            ["programme_id"], ["programme.id"], name=op.f("fk_lien_acces_programme_id"), ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["utilisateur_id"],
            ["utilisateur.id"],
            name=op.f("fk_lien_acces_utilisateur_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("empreinte", name=op.f("pk_lien_acces")),
    )
    op.create_table(
        "module",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("programme_id", sa.String(length=36), nullable=False),
        sa.Column("semestre_id", sa.String(length=36), nullable=False),
        sa.Column("code", sa.String(length=60), nullable=False),
        sa.Column("numero", sa.Integer(), nullable=True),
        sa.Column("nom", sa.String(length=200), nullable=False),
        sa.Column("ordre", sa.Integer(), nullable=False),
        sa.Column("teinte", sa.Integer(), nullable=False),
        sa.Column("ton", sa.String(length=20), nullable=False),
        sa.Column("importe", sa.JSON(), nullable=False),
        sa.Column("archive_le", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("teinte >= 0 AND teinte < 360", name=op.f("ck_module_teinte")),
        sa.ForeignKeyConstraint(
            ["semestre_id", "programme_id"],
            ["semestre.id", "semestre.programme_id"],
            name=op.f("fk_module_semestre_id_programme_id"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_module")),
        sa.UniqueConstraint("id", "programme_id", name=op.f("uq_module_id_programme_id")),
        sa.UniqueConstraint("programme_id", "code", name=op.f("uq_module_programme_id_code")),
    )
    op.create_table(
        "session",
        sa.Column("empreinte", sa.String(length=64), nullable=False),
        sa.Column("utilisateur_id", sa.String(length=36), nullable=False),
        sa.Column("cree_le", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expire_le", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["utilisateur_id"], ["utilisateur.id"], name=op.f("fk_session_utilisateur_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("empreinte", name=op.f("pk_session")),
    )
    op.create_index(op.f("ix_session_utilisateur_id"), "session", ["utilisateur_id"], unique=False)
    op.create_table(
        "ligne",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("programme_id", sa.String(length=36), nullable=False),
        sa.Column("module_id", sa.String(length=36), nullable=False),
        sa.Column("code_import", sa.String(length=60), nullable=False),
        sa.Column("ordre", sa.Integer(), nullable=False),
        sa.Column("numero", sa.Integer(), nullable=True),
        sa.Column("libelle", sa.String(length=500), nullable=False),
        sa.Column("page_lisa", sa.String(length=500), nullable=True),
        sa.Column("note_import", sa.String(length=500), nullable=True),
        sa.Column("importe", sa.JSON(), nullable=False),
        sa.Column("archive_le", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["module_id", "programme_id"],
            ["module.id", "module.programme_id"],
            name=op.f("fk_ligne_module_id_programme_id"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ligne")),
        sa.UniqueConstraint("id", "programme_id", name=op.f("uq_ligne_id_programme_id")),
        sa.UniqueConstraint("programme_id", "code_import", name=op.f("uq_ligne_programme_id_code_import")),
    )
    op.create_index(op.f("ix_ligne_module_id_ligne_ordre"), "ligne", ["module_id", "ordre"], unique=False)
    op.create_index(
        op.f("ix_ligne_programme_id_ligne_numero"), "ligne", ["programme_id", "numero"], unique=False
    )
    op.create_table(
        "ligne_college",
        sa.Column("ligne_id", sa.String(length=36), nullable=False),
        sa.Column("college_id", sa.String(length=36), nullable=False),
        sa.Column("programme_id", sa.String(length=36), nullable=False),
        sa.Column("rang", sa.Integer(), nullable=False),
        sa.CheckConstraint("rang >= 0", name=op.f("ck_ligne_college_rang")),
        sa.ForeignKeyConstraint(
            ["college_id", "programme_id"],
            ["college.id", "college.programme_id"],
            name=op.f("fk_ligne_college_college_id_programme_id"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["ligne_id", "programme_id"],
            ["ligne.id", "ligne.programme_id"],
            name=op.f("fk_ligne_college_ligne_id_programme_id"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("ligne_id", "college_id", name=op.f("pk_ligne_college")),
    )
