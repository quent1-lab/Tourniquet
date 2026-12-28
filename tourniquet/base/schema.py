"""Schéma de la base. Toute modification passe par une migration."""

import uuid
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import sqlalchemy as sa
from sqlalchemy.types import TypeDecorator

CODE_SDD = "sdd:"  # début réservé des codes d'import des SDD
ENTIER_MAX = 2**31 - 1  # le plus grand identifiant, quelle que soit la base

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


def jour_local(instant: datetime) -> date:
    """Le jour de l'étudiant : le serveur compte en UTC."""
    try:
        return instant.astimezone(ZoneInfo("Europe/Paris")).date()
    except ZoneInfoNotFoundError:  # système sans fuseaux
        return instant.date()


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
    sa.Column("sessions", sa.Integer, nullable=False),
    sa.Column("bareme", sa.Integer, nullable=False),
    sa.Column("lisa", sa.String(300), nullable=False),
    sa.Column("cree_le", Instant, nullable=False),
    sa.UniqueConstraint("faculte_id", "nom"),
    sa.CheckConstraint("sessions > 0 AND bareme > 0", name="reglages"),
)

# Une clé d'étape, de niveau ou de rythme est stable et ne se réutilise jamais ; son nom peut changer.
etape = sa.Table(
    "etape",
    metadata,
    _id(),
    sa.Column("programme_id", sa.ForeignKey("programme.id", ondelete="RESTRICT"), nullable=False),
    sa.Column("cle", sa.String(30), nullable=False),
    sa.Column("nom", sa.String(60), nullable=False),
    sa.Column("ordre", sa.Integer, nullable=False),
    sa.Column("passages", sa.Integer, nullable=False),  # tours prévus pour cette étape
    sa.Column("type", sa.String(10), nullable=False),  # de quelles lignes : items ou SDD
    # Chacun de ses tours peut recevoir une note.
    sa.Column("notee", sa.Boolean(create_constraint=False), nullable=False, server_default=sa.false()),
    # Comptée à part des tours : le DP, l'entraînement des ECOS. `apres` : le tour après lequel la proposer.
    sa.Column("a_part", sa.Boolean(create_constraint=False), nullable=False, server_default=sa.false()),
    sa.Column("apres", sa.Integer),
    sa.UniqueConstraint("programme_id", "cle"),
    sa.CheckConstraint("passages > 0", name="passages"),
    sa.CheckConstraint("type IN ('item', 'sdd')", name="type"),
)

niveau = sa.Table(
    "niveau",
    metadata,
    _id(),
    sa.Column("programme_id", sa.ForeignKey("programme.id", ondelete="RESTRICT"), nullable=False),
    sa.Column("cle", sa.String(30), nullable=False),
    sa.Column("nom", sa.String(60), nullable=False),
    sa.Column("couleur", sa.String(7), nullable=False),
    sa.Column("ordre", sa.Integer, nullable=False),
    sa.UniqueConstraint("programme_id", "cle"),
)

# Items par semaine selon la période. « normal » vaut hors de toute période ; zéro : aucun travail prévu.
rythme = sa.Table(
    "rythme",
    metadata,
    _id(),
    sa.Column("programme_id", sa.ForeignKey("programme.id", ondelete="RESTRICT"), nullable=False),
    sa.Column("cle", sa.String(30), nullable=False),
    sa.Column("nom", sa.String(60), nullable=False),
    sa.Column("par_semaine", sa.Integer, nullable=False),
    sa.Column("ordre", sa.Integer, nullable=False),
    sa.UniqueConstraint("programme_id", "cle"),
    sa.CheckConstraint("par_semaine >= 0", name="par_semaine"),
)

annee = sa.Table(
    "annee",
    metadata,
    sa.Column("programme_id", sa.ForeignKey("programme.id", ondelete="RESTRICT"), primary_key=True),
    sa.Column("nom", sa.String(20), primary_key=True),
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

# Un item, dans un module ; ou une situation de départ des ECOS (SDD), dans ceux que dit `ligne_module`.
ligne = sa.Table(
    "ligne",
    metadata,
    _id(),
    sa.Column("programme_id", sa.String(36), nullable=False),
    sa.Column("type", sa.String(10), nullable=False),
    sa.Column("module_id", sa.String(36)),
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
    sa.CheckConstraint(
        "(type = 'item' AND module_id IS NOT NULL) OR (type = 'sdd' AND module_id IS NULL)", name="type"
    ),
    sa.Index(None, "module_id", "ordre"),
    sa.Index(None, "programme_id", "numero"),
)

ligne_module = sa.Table(
    "ligne_module",
    metadata,
    sa.Column("ligne_id", sa.String(36), primary_key=True),
    sa.Column("module_id", sa.String(36), primary_key=True, index=True),
    sa.Column("programme_id", sa.String(36), nullable=False),
    sa.Column("ordre", sa.Integer, nullable=False),
    sa.ForeignKeyConstraint(
        ["ligne_id", "programme_id"], ["ligne.id", "ligne.programme_id"], ondelete="RESTRICT"
    ),
    sa.ForeignKeyConstraint(
        ["module_id", "programme_id"], ["module.id", "module.programme_id"], ondelete="RESTRICT"
    ),
)

# Les collèges sont nationaux : communs à tous les programmes.
college = sa.Table("college", metadata, _id(), sa.Column("nom", sa.String(200), nullable=False, unique=True))

ligne_college = sa.Table(
    "ligne_college",
    metadata,
    sa.Column("ligne_id", sa.ForeignKey("ligne.id", ondelete="RESTRICT"), primary_key=True),
    sa.Column("college_id", sa.ForeignKey("college.id", ondelete="RESTRICT"), primary_key=True),
    sa.Column("rang", sa.Integer, nullable=False),  # 0 : collège principal
    sa.UniqueConstraint("ligne_id", "rang"),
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
    sa.Column("style", sa.String(20)),  # vide : celui du site
    sa.Column("depart_le", Instant),  # vide : « Tu en es où ? » attend encore une réponse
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

# Clé donnée à un assistant : il agit pour la personne, dans la limite de ces droits.
acces = sa.Table(
    "acces",
    metadata,
    sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
    sa.Column(
        "utilisateur_id", sa.ForeignKey("utilisateur.id", ondelete="CASCADE"), nullable=False, index=True
    ),
    sa.Column("empreinte", sa.String(64), nullable=False, unique=True),
    sa.Column("nom", sa.String(60), nullable=False),
    sa.Column("droits", sa.String(20), nullable=False),
    sa.Column("textes", sa.Boolean(create_constraint=False), nullable=False),  # remarques et bloc-notes
    # Importer les SDD du programme : administration seulement.
    sa.Column("sdd", sa.Boolean(create_constraint=False), nullable=False, server_default=sa.false()),
    sa.Column("cree_le", Instant, nullable=False),
    sa.Column("expire_le", Instant, nullable=False),
    sa.Column("utilise_le", Instant),
    sa.CheckConstraint("droits IN ('lire', 'preparer', 'cocher')", name="droits"),
    sqlite_autoincrement=True,
)

lien_acces = sa.Table(
    "lien_acces",
    metadata,
    sa.Column("empreinte", sa.String(64), primary_key=True),
    sa.Column("type", sa.String(20), nullable=False),
    sa.Column("email", sa.String(254)),  # invitation seulement
    sa.Column("role", sa.String(20)),  # invitation seulement
    sa.Column("programme_id", sa.ForeignKey("programme.id", ondelete="RESTRICT")),  # invitation seulement
    sa.Column(
        "utilisateur_id", sa.ForeignKey("utilisateur.id", ondelete="CASCADE")
    ),  # mot de passe seulement
    sa.Column("cree_le", Instant, nullable=False),
    sa.Column("expire_le", Instant, nullable=False),
    sa.Column("utilise_le", Instant),
    sa.CheckConstraint(
        "(type = 'invitation' AND email IS NOT NULL AND role IS NOT NULL AND utilisateur_id IS NULL)"
        " OR (type = 'mot_de_passe' AND email IS NULL AND role IS NULL AND utilisateur_id IS NOT NULL)",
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

# --- Suivi : personnel. Des faits datés, aucun total : tout le reste se calcule. ---


def _a_utilisateur(**options) -> sa.Column:
    return sa.Column("utilisateur_id", sa.ForeignKey("utilisateur.id", ondelete="CASCADE"), **options)


# Tours et niveaux saisis en une fois ; sert à les annuler ensemble.
lot = sa.Table(
    "lot",
    metadata,
    sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
    _a_utilisateur(nullable=False, index=True),
    sa.Column("cree_le", Instant, nullable=False),
    sqlite_autoincrement=True,
)


def _au_lot() -> sa.Column:
    return sa.Column("lot_id", sa.ForeignKey("lot.id", ondelete="SET NULL"), index=True)


realisation = sa.Table(
    "realisation",
    metadata,
    _a_utilisateur(primary_key=True),
    sa.Column("ligne_id", sa.ForeignKey("ligne.id", ondelete="RESTRICT"), primary_key=True),
    sa.Column("etape_id", sa.ForeignKey("etape.id", ondelete="RESTRICT"), primary_key=True),
    sa.Column("passage", sa.Integer, primary_key=True),
    sa.Column("fait_le", sa.Date),  # jour de l'étudiant ; vide si inconnu
    sa.Column("cree_le", Instant, nullable=False),
    sa.Column("note", sa.Numeric(5, 2, asdecimal=False)),  # facultative, seulement si l'étape est notée
    sa.Column("bareme", sa.Integer),  # celui du jour, comme pour une annale
    _au_lot(),
    sa.CheckConstraint("passage > 0", name="passage"),
    sa.CheckConstraint(
        "(note IS NULL AND bareme IS NULL) OR (bareme IS NOT NULL AND note >= 0 AND note <= bareme)",
        name="note",
    ),
)

# Historique : la ligne au plus grand identifiant vaut aujourd'hui.
maitrise = sa.Table(
    "maitrise",
    metadata,
    sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
    _a_utilisateur(nullable=False),
    sa.Column("ligne_id", sa.ForeignKey("ligne.id", ondelete="RESTRICT"), nullable=False),
    sa.Column("niveau_id", sa.ForeignKey("niveau.id", ondelete="RESTRICT")),  # vide : plus évalué
    sa.Column("le", Instant, nullable=False),
    _au_lot(),
    sa.Index(None, "utilisateur_id", "ligne_id"),
    sqlite_autoincrement=True,
)

remarque = sa.Table(
    "remarque",
    metadata,
    _a_utilisateur(primary_key=True),
    sa.Column("ligne_id", sa.ForeignKey("ligne.id", ondelete="RESTRICT"), primary_key=True),
    sa.Column("texte", sa.Text, nullable=False),
    sa.Column("modifie_le", Instant, nullable=False),
)

# L'ordre de saisie est celui des identifiants.
note_annale = sa.Table(
    "note_annale",
    metadata,
    sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
    _a_utilisateur(nullable=False),
    sa.Column("module_id", sa.ForeignKey("module.id", ondelete="RESTRICT"), nullable=False),
    sa.Column("annee", sa.String(20), nullable=False),
    sa.Column("session", sa.Integer, nullable=False),
    sa.Column("note", sa.Numeric(5, 2, asdecimal=False), nullable=False),
    sa.Column("bareme", sa.Integer, nullable=False),  # celui du jour : le réglage peut changer ensuite
    sa.Column("cree_le", Instant, nullable=False),
    sa.Column("supprime_le", Instant),
    sa.Index(None, "utilisateur_id", "module_id"),
    sa.CheckConstraint("note >= 0 AND note <= bareme", name="note"),
    sqlite_autoincrement=True,
)

bloc_note = sa.Table(
    "bloc_note",
    metadata,
    sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
    _a_utilisateur(nullable=False, index=True),
    sa.Column("texte", sa.Text, nullable=False),
    sa.Column("cree_le", Instant, nullable=False),
    sa.Column("modifie_le", Instant, nullable=False),
    sa.Column("supprime_le", Instant),
    sqlite_autoincrement=True,
)

# --- Planning : personnel. Les objectifs se calculent, ils ne s'enregistrent pas. ---

partiel = sa.Table(
    "partiel",
    metadata,
    sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
    _a_utilisateur(nullable=False, index=True),
    sa.Column("nom", sa.String(60), nullable=False),
    sa.Column("jour", sa.Date, nullable=False),
    sa.Column("supprime_le", Instant),
    sa.Column("debut", sa.Date),  # des révisions ; vide, il se déduit des autres partiels
    sqlite_autoincrement=True,
)

partiel_module = sa.Table(
    "partiel_module",
    metadata,
    sa.Column("partiel_id", sa.ForeignKey("partiel.id", ondelete="CASCADE"), primary_key=True),
    sa.Column("module_id", sa.ForeignKey("module.id", ondelete="RESTRICT"), primary_key=True),
    sa.Column("tours", sa.Integer, nullable=False),
    sa.CheckConstraint("tours > 0", name="tours"),
)

# À part des partiels : ni objectif, ni début de révisions, ni rythme.
jour_ecos = sa.Table(
    "jour_ecos",
    metadata,
    sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
    _a_utilisateur(nullable=False, index=True),
    sa.Column("jour", sa.Date, nullable=False),
    sa.Column("supprime_le", Instant),
    sqlite_autoincrement=True,
)

# Deux périodes qui se recouvrent : celle au plus grand identifiant l'emporte.
periode = sa.Table(
    "periode",
    metadata,
    sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
    _a_utilisateur(nullable=False, index=True),
    sa.Column("type", sa.String(20), nullable=False),
    sa.Column("debut", sa.Date, nullable=False),
    sa.Column("fin", sa.Date, nullable=False),
    sa.Column("rythme_id", sa.ForeignKey("rythme.id", ondelete="RESTRICT"), nullable=False),
    sa.Column("supprime_le", Instant),
    sa.CheckConstraint("fin >= debut", name="dates"),
    sqlite_autoincrement=True,
)

# Sans étape, la séance porte sur le tour entier.
seance = sa.Table(
    "seance",
    metadata,
    sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
    _a_utilisateur(nullable=False, index=True),
    sa.Column("titre", sa.String(60), nullable=False),
    sa.Column("jour", sa.Date, nullable=False),
    sa.Column("supprime_le", Instant),
    sa.Column(
        "par_assistant", sa.Boolean(create_constraint=False), nullable=False, server_default=sa.false()
    ),
    sqlite_autoincrement=True,
)

seance_etape = sa.Table(
    "seance_etape",
    metadata,
    sa.Column("seance_id", sa.ForeignKey("seance.id", ondelete="CASCADE"), primary_key=True),
    sa.Column("etape_id", sa.ForeignKey("etape.id", ondelete="RESTRICT"), primary_key=True),
)

seance_ligne = sa.Table(
    "seance_ligne",
    metadata,
    sa.Column("seance_id", sa.ForeignKey("seance.id", ondelete="CASCADE"), primary_key=True),
    sa.Column("ligne_id", sa.ForeignKey("ligne.id", ondelete="RESTRICT"), primary_key=True),
    sa.Column("rang", sa.Integer, nullable=False),
)

# --- Réglages : personnels. Une ligne ou une valeur n'existe que si elle s'écarte du programme. ---

reglage = sa.Table(
    "reglage",
    metadata,
    _a_utilisateur(primary_key=True),
    sa.Column("programme_id", sa.ForeignKey("programme.id", ondelete="RESTRICT"), primary_key=True),
    sa.Column("sessions", sa.Integer),
    sa.Column("semestre_id", sa.ForeignKey("semestre.id", ondelete="RESTRICT")),  # montré à l'ouverture
    sa.CheckConstraint("sessions > 0", name="nombres"),
)

etape_masquee = sa.Table(
    "etape_masquee",
    metadata,
    _a_utilisateur(primary_key=True),
    sa.Column("etape_id", sa.ForeignKey("etape.id", ondelete="RESTRICT"), primary_key=True),
)

etape_reglee = sa.Table(
    "etape_reglee",
    metadata,
    _a_utilisateur(primary_key=True),
    sa.Column("etape_id", sa.ForeignKey("etape.id", ondelete="RESTRICT"), primary_key=True),
    sa.Column("passages", sa.Integer, nullable=False),
    sa.Column("apres", sa.Integer),  # vide : celui du programme
    sa.CheckConstraint("passages > 0", name="passages"),
)

# Ajoutée par la personne (suivie) ou retirée de celles du programme (non suivie).
annee_choisie = sa.Table(
    "annee_choisie",
    metadata,
    _a_utilisateur(primary_key=True),
    sa.Column("programme_id", sa.ForeignKey("programme.id", ondelete="RESTRICT"), primary_key=True),
    sa.Column("nom", sa.String(20), primary_key=True),
    sa.Column("suivie", sa.Boolean(create_constraint=False), nullable=False),
)

rythme_choisi = sa.Table(
    "rythme_choisi",
    metadata,
    _a_utilisateur(primary_key=True),
    sa.Column("rythme_id", sa.ForeignKey("rythme.id", ondelete="RESTRICT"), primary_key=True),
    sa.Column("par_semaine", sa.Integer, nullable=False),
    sa.CheckConstraint("par_semaine > 0", name="par_semaine"),
)
