"""Suivi personnel, et programme en troisième forme normale."""

import json
import uuid

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"

COULEURS = {"a_revoir": "#f2937e", "moyen": "#f0c25c", "acquis": "#6fc29a"}


def _lignes(requete: str) -> list[dict]:
    return [dict(r) for r in op.get_bind().execute(sa.text(requete)).mappings()]


def _recreer(nom: str, lignes: list[dict], *elements) -> None:
    op.drop_table(nom)
    table = op.create_table(nom, *elements)
    if lignes:
        op.bulk_insert(table, lignes)


def _instant() -> sa.DateTime:
    return sa.DateTime(timezone=True)


def upgrade() -> None:
    _reglages()
    _colleges()
    _liens()
    _suivi()


def _reglages() -> None:
    anciens = _lignes("SELECT id, reglages FROM programme")
    etape = op.create_table(
        "etape",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("programme_id", sa.String(36), nullable=False),
        sa.Column("cle", sa.String(30), nullable=False),
        sa.Column("nom", sa.String(60), nullable=False),
        sa.Column("ordre", sa.Integer, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_etape")),
        sa.UniqueConstraint("programme_id", "cle", name=op.f("uq_etape_programme_id_cle")),
        sa.ForeignKeyConstraint(
            ["programme_id"], ["programme.id"], name=op.f("fk_etape_programme_id"), ondelete="RESTRICT"
        ),
    )
    niveau = op.create_table(
        "niveau",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("programme_id", sa.String(36), nullable=False),
        sa.Column("cle", sa.String(30), nullable=False),
        sa.Column("nom", sa.String(60), nullable=False),
        sa.Column("couleur", sa.String(7), nullable=False),
        sa.Column("ordre", sa.Integer, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_niveau")),
        sa.UniqueConstraint("programme_id", "cle", name=op.f("uq_niveau_programme_id_cle")),
        sa.ForeignKeyConstraint(
            ["programme_id"], ["programme.id"], name=op.f("fk_niveau_programme_id"), ondelete="RESTRICT"
        ),
    )
    annee = op.create_table(
        "annee",
        sa.Column("programme_id", sa.String(36), nullable=False),
        sa.Column("nom", sa.String(20), nullable=False),
        sa.PrimaryKeyConstraint("programme_id", "nom", name=op.f("pk_annee")),
        sa.ForeignKeyConstraint(
            ["programme_id"], ["programme.id"], name=op.f("fk_annee_programme_id"), ondelete="RESTRICT"
        ),
    )
    with op.batch_alter_table("programme") as lot:
        lot.add_column(sa.Column("passages", sa.Integer))
        lot.add_column(sa.Column("sessions", sa.Integer))
        lot.add_column(sa.Column("bareme", sa.Integer))
        lot.add_column(sa.Column("lisa", sa.String(300)))
    for p in anciens:
        r = p["reglages"] if isinstance(p["reglages"], dict) else json.loads(p["reglages"])
        op.get_bind().execute(
            sa.text(
                "UPDATE programme SET passages = :passages, sessions = :sessions, bareme = :bareme,"
                " lisa = :lisa WHERE id = :id"
            ),
            {"id": p["id"]} | {k: r[k] for k in ("passages", "sessions", "bareme", "lisa")},
        )

        def commun(rang, valeurs, programme=p["id"]):
            return {
                "id": str(uuid.uuid4()),
                "programme_id": programme,
                "cle": valeurs["cle"],
                "nom": valeurs["nom"],
                "ordre": rang,
            }

        op.bulk_insert(etape, [commun(i, e) for i, e in enumerate(r["etapes"])])
        op.bulk_insert(
            niveau, [commun(i, n) | {"couleur": COULEURS[n["cle"]]} for i, n in enumerate(r["niveaux"])]
        )
        op.bulk_insert(annee, [{"programme_id": p["id"], "nom": a} for a in r["annees"]])
    with op.batch_alter_table("programme") as lot:
        lot.drop_column("reglages")
        for colonne in ("passages", "sessions", "bareme"):
            lot.alter_column(colonne, existing_type=sa.Integer, nullable=False)
        lot.alter_column("lisa", existing_type=sa.String(300), nullable=False)
        lot.create_check_constraint(
            op.f("ck_programme_reglages"), "passages > 0 AND sessions > 0 AND bareme > 0"
        )


def _colleges() -> None:
    liens = _lignes("SELECT ligne_id, college_id, rang FROM ligne_college")
    colleges = _lignes("SELECT id, nom FROM college ORDER BY id")
    garde: dict[str, str] = {}
    for c in colleges:
        garde.setdefault(c["nom"], c["id"])
    vers = {c["id"]: garde[c["nom"]] for c in colleges}
    op.drop_table("ligne_college")
    _recreer(
        "college",
        [{"id": i, "nom": n} for n, i in garde.items()],
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("nom", sa.String(200), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_college")),
        sa.UniqueConstraint("nom", name=op.f("uq_college_nom")),
    )
    table = op.create_table(
        "ligne_college",
        sa.Column("ligne_id", sa.String(36), nullable=False),
        sa.Column("college_id", sa.String(36), nullable=False),
        sa.Column("rang", sa.Integer, nullable=False),
        sa.PrimaryKeyConstraint("ligne_id", "college_id", name=op.f("pk_ligne_college")),
        sa.UniqueConstraint("ligne_id", "rang", name=op.f("uq_ligne_college_ligne_id_rang")),
        sa.CheckConstraint("rang >= 0", name=op.f("ck_ligne_college_rang")),
        sa.ForeignKeyConstraint(
            ["ligne_id"], ["ligne.id"], name=op.f("fk_ligne_college_ligne_id"), ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["college_id"], ["college.id"], name=op.f("fk_ligne_college_college_id"), ondelete="RESTRICT"
        ),
    )
    if liens:
        op.bulk_insert(table, [x | {"college_id": vers[x["college_id"]]} for x in liens])


def _liens() -> None:
    # Les liens de mot de passe ne durent qu'un jour : ils se redemandent. Les invitations sont gardées.
    op.execute("DELETE FROM lien_acces WHERE type = 'mot_de_passe'")
    with op.batch_alter_table("lien_acces") as lot:
        lot.drop_constraint(op.f("ck_lien_acces_type"), type_="check")
        lot.alter_column("email", existing_type=sa.String(254), nullable=True)
        lot.create_check_constraint(
            op.f("ck_lien_acces_type"),
            "(type = 'invitation' AND email IS NOT NULL AND role IS NOT NULL AND utilisateur_id IS NULL)"
            " OR (type = 'mot_de_passe' AND email IS NULL AND role IS NULL AND utilisateur_id IS NOT NULL)",
        )


def _cles(table: str, *autres: tuple[str, str]) -> list:
    return [
        sa.ForeignKeyConstraint(
            ["utilisateur_id"],
            ["utilisateur.id"],
            name=op.f(f"fk_{table}_utilisateur_id"),
            ondelete="CASCADE",
        ),
        *(
            sa.ForeignKeyConstraint(
                [colonne], [f"{cible}.id"], name=op.f(f"fk_{table}_{colonne}"), ondelete="RESTRICT"
            )
            for colonne, cible in autres
        ),
    ]


def _suivi() -> None:
    op.create_table(
        "realisation",
        sa.Column("utilisateur_id", sa.String(36), nullable=False),
        sa.Column("ligne_id", sa.String(36), nullable=False),
        sa.Column("etape_id", sa.String(36), nullable=False),
        sa.Column("passage", sa.Integer, nullable=False),
        sa.Column("fait_le", sa.Date),
        sa.Column("cree_le", _instant(), nullable=False),
        sa.PrimaryKeyConstraint(
            "utilisateur_id", "ligne_id", "etape_id", "passage", name=op.f("pk_realisation")
        ),
        sa.CheckConstraint("passage > 0", name=op.f("ck_realisation_passage")),
        *_cles("realisation", ("ligne_id", "ligne"), ("etape_id", "etape")),
    )
    op.create_table(
        "maitrise",
        sa.Column("id", sa.Integer, autoincrement=True, nullable=False),
        sa.Column("utilisateur_id", sa.String(36), nullable=False),
        sa.Column("ligne_id", sa.String(36), nullable=False),
        sa.Column("niveau_id", sa.String(36)),
        sa.Column("le", _instant(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_maitrise")),
        *_cles("maitrise", ("ligne_id", "ligne"), ("niveau_id", "niveau")),
        sqlite_autoincrement=True,
    )
    op.create_index(
        op.f("ix_maitrise_utilisateur_id_maitrise_ligne_id"), "maitrise", ["utilisateur_id", "ligne_id"]
    )
    op.create_table(
        "remarque",
        sa.Column("utilisateur_id", sa.String(36), nullable=False),
        sa.Column("ligne_id", sa.String(36), nullable=False),
        sa.Column("texte", sa.Text, nullable=False),
        sa.Column("modifie_le", _instant(), nullable=False),
        sa.PrimaryKeyConstraint("utilisateur_id", "ligne_id", name=op.f("pk_remarque")),
        *_cles("remarque", ("ligne_id", "ligne")),
    )
    op.create_table(
        "note_annale",
        sa.Column("id", sa.Integer, autoincrement=True, nullable=False),
        sa.Column("utilisateur_id", sa.String(36), nullable=False),
        sa.Column("module_id", sa.String(36), nullable=False),
        sa.Column("annee", sa.String(20), nullable=False),
        sa.Column("session", sa.Integer, nullable=False),
        sa.Column("note", sa.Numeric(5, 2), nullable=False),
        sa.Column("bareme", sa.Integer, nullable=False),
        sa.Column("cree_le", _instant(), nullable=False),
        sa.Column("supprime_le", _instant()),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_note_annale")),
        sa.CheckConstraint("note >= 0 AND note <= bareme", name=op.f("ck_note_annale_note")),
        *_cles("note_annale", ("module_id", "module")),
        sqlite_autoincrement=True,
    )
    op.create_index(
        op.f("ix_note_annale_utilisateur_id_note_annale_module_id"),
        "note_annale",
        ["utilisateur_id", "module_id"],
    )
    op.create_table(
        "bloc_note",
        sa.Column("id", sa.Integer, autoincrement=True, nullable=False),
        sa.Column("utilisateur_id", sa.String(36), nullable=False),
        sa.Column("texte", sa.Text, nullable=False),
        sa.Column("cree_le", _instant(), nullable=False),
        sa.Column("modifie_le", _instant(), nullable=False),
        sa.Column("supprime_le", _instant()),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_bloc_note")),
        *_cles("bloc_note"),
        sqlite_autoincrement=True,
    )
    op.create_index(op.f("ix_bloc_note_utilisateur_id"), "bloc_note", ["utilisateur_id"])
