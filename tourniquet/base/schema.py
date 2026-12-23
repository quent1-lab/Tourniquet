"""Schéma de la base. Toute modification passe par une migration."""

import uuid
from datetime import UTC, datetime

import sqlalchemy as sa
from sqlalchemy.types import TypeDecorator

# Des contraintes nommées, sans quoi une migration SQLite ne saurait pas les retrouver.
metadata = sa.MetaData(
    naming_convention={
        "ix": "ix_%(column_0_N_label)s",
        "uq": "uq_%(table_name)s_%(column_0_N_name)s",
        "ck": "ck_%(table_name)s_%(constraint_name)s",
        "fk": "fk_%(table_name)s_%(column_0_N_name)s",
        "pk": "pk_%(table_name)s",
    }
)


class Instant(TypeDecorator):
    """Instant en UTC, toujours avec fuseau côté Python."""

    impl = sa.DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("instant sans fuseau")
        value = value.astimezone(UTC)
        return value.replace(tzinfo=None) if dialect.name == "sqlite" else value

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def nouvel_id() -> str:
    return str(uuid.uuid4())


def maintenant() -> datetime:
    return datetime.now(UTC)


def _id() -> sa.Column:
    return sa.Column("id", sa.String(36), primary_key=True)


# --- Programme : commun, dépend de la faculté. Rien n'y est supprimé, tout s'archive. ---

faculte = sa.Table("faculte", metadata, _id(), sa.Column("nom", sa.String(200), nullable=False, unique=True))

programme = sa.Table(
    "programme",
    metadata,
    _id(),
    sa.Column("faculte_id", sa.ForeignKey("faculte.id", ondelete="RESTRICT"), nullable=False),
    sa.Column("nom", sa.String(200), nullable=False),
    sa.Column("reglages", sa.JSON, nullable=False),
    sa.Column("cree_le", Instant, nullable=False),
    sa.UniqueConstraint("faculte_id", "nom"),
)

semestre = sa.Table(
    "semestre",
    metadata,
    _id(),
    sa.Column("programme_id", sa.ForeignKey("programme.id", ondelete="RESTRICT"), nullable=False),
    sa.Column("code", sa.String(60), nullable=False),
    sa.Column("nom", sa.String(200), nullable=False),
    sa.Column("ordre", sa.Integer, nullable=False),
    sa.Column("importe", sa.JSON, nullable=False),
    sa.Column("archive_le", Instant),
    sa.UniqueConstraint("programme_id", "code"),
    sa.UniqueConstraint("id", "programme_id"),
)

module = sa.Table(
    "module",
    metadata,
    _id(),
    sa.Column("programme_id", sa.String(36), nullable=False),
    sa.Column("semestre_id", sa.String(36), nullable=False),
    sa.Column("code", sa.String(60), nullable=False),
    sa.Column("numero", sa.Integer),
    sa.Column("nom", sa.String(200), nullable=False),
    sa.Column("ordre", sa.Integer, nullable=False),
    sa.Column("teinte", sa.Integer, nullable=False),
    sa.Column("ton", sa.String(20), nullable=False),
    sa.Column("importe", sa.JSON, nullable=False),
    sa.Column("archive_le", Instant),
    sa.UniqueConstraint("programme_id", "code"),
    sa.UniqueConstraint("id", "programme_id"),
    sa.ForeignKeyConstraint(
        ["semestre_id", "programme_id"], ["semestre.id", "semestre.programme_id"], ondelete="RESTRICT"
    ),
    sa.CheckConstraint("teinte >= 0 AND teinte < 360", name="teinte"),
)

ligne = sa.Table(
    "ligne",
    metadata,
    _id(),
    sa.Column("programme_id", sa.String(36), nullable=False),
    sa.Column("module_id", sa.String(36), nullable=False),
    sa.Column("code_import", sa.String(60), nullable=False),
    sa.Column("ordre", sa.Integer, nullable=False),
    sa.Column("numero", sa.Integer),  # numéro national ; peut manquer ou se répéter
    sa.Column("libelle", sa.String(500), nullable=False),
    sa.Column("page_lisa", sa.String(500)),
    sa.Column("note_import", sa.String(500)),
    sa.Column("importe", sa.JSON, nullable=False),  # valeurs du dernier fichier : révèle les corrections
    sa.Column("archive_le", Instant),
    sa.UniqueConstraint("programme_id", "code_import"),
    sa.UniqueConstraint("id", "programme_id"),
    sa.ForeignKeyConstraint(
        ["module_id", "programme_id"], ["module.id", "module.programme_id"], ondelete="RESTRICT"
    ),
    sa.Index(None, "module_id", "ordre"),
    sa.Index(None, "programme_id", "numero"),
)

college = sa.Table(
    "college",
    metadata,
    _id(),
    sa.Column("programme_id", sa.ForeignKey("programme.id", ondelete="RESTRICT"), nullable=False),
    sa.Column("nom", sa.String(200), nullable=False),
    sa.UniqueConstraint("programme_id", "nom"),
    sa.UniqueConstraint("id", "programme_id"),
)

ligne_college = sa.Table(
    "ligne_college",
    metadata,
    sa.Column("ligne_id", sa.String(36), primary_key=True),
    sa.Column("college_id", sa.String(36), primary_key=True),
    sa.Column("programme_id", sa.String(36), nullable=False),
    sa.Column("rang", sa.Integer, nullable=False),  # 0 : collège principal
    sa.ForeignKeyConstraint(
        ["ligne_id", "programme_id"], ["ligne.id", "ligne.programme_id"], ondelete="RESTRICT"
    ),
    sa.ForeignKeyConstraint(
        ["college_id", "programme_id"], ["college.id", "college.programme_id"], ondelete="RESTRICT"
    ),
    sa.CheckConstraint("rang >= 0", name="rang"),
)

# --- Comptes : personnel, disparaît avec l'utilisateur. ---

utilisateur = sa.Table(
    "utilisateur",
    metadata,
    _id(),
    sa.Column("email", sa.String(254), nullable=False, unique=True),  # forme normalisée
    sa.Column("nom", sa.String(100), nullable=False),
    sa.Column("mot_de_passe", sa.String(200), nullable=False),
    sa.Column("role", sa.String(20), nullable=False),
    sa.Column("programme_id", sa.ForeignKey("programme.id", ondelete="RESTRICT")),
    sa.Column("actif", sa.Boolean(create_constraint=False), nullable=False),
    sa.Column("cree_le", Instant, nullable=False),
    sa.CheckConstraint("role IN ('admin', 'membre')", name="role"),
)

session = sa.Table(
    "session",
    metadata,
    sa.Column("empreinte", sa.String(64), primary_key=True),
    sa.Column(
        "utilisateur_id", sa.ForeignKey("utilisateur.id", ondelete="CASCADE"), nullable=False, index=True
    ),
    sa.Column("cree_le", Instant, nullable=False),
    sa.Column("expire_le", Instant, nullable=False),
)

lien_acces = sa.Table(
    "lien_acces",
    metadata,
    sa.Column("empreinte", sa.String(64), primary_key=True),
    sa.Column("type", sa.String(20), nullable=False),
    sa.Column("email", sa.String(254), nullable=False),
    sa.Column("role", sa.String(20)),  # invitation seulement
    sa.Column("programme_id", sa.ForeignKey("programme.id", ondelete="RESTRICT")),  # invitation seulement
    sa.Column(
        "utilisateur_id", sa.ForeignKey("utilisateur.id", ondelete="CASCADE")
    ),  # mot de passe seulement
    sa.Column("cree_le", Instant, nullable=False),
    sa.Column("expire_le", Instant, nullable=False),
    sa.Column("utilise_le", Instant),
    sa.CheckConstraint(
        "(type = 'invitation' AND role IS NOT NULL AND utilisateur_id IS NULL)"
        " OR (type = 'mot_de_passe' AND role IS NULL AND utilisateur_id IS NOT NULL)",
        name="type",
    ),
)

tentative = sa.Table(
    "tentative",
    metadata,
    sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
    sa.Column("cle", sa.String(64), nullable=False),
    sa.Column("le", Instant, nullable=False),
    sa.Index(None, "cle", "le"),
)
