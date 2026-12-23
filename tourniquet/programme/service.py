"""Créer et lire un programme."""

from collections import defaultdict

import sqlalchemy as sa

from tourniquet.acteur import Acteur
from tourniquet.base import schema as t
from tourniquet.erreurs import Conflit, Introuvable, Invalide
from tourniquet.programme.defauts import REGLAGES


def creer(c: sa.Connection, acteur: Acteur, faculte: str, nom: str) -> str:
    acteur.exiger_admin()
    faculte, nom = faculte.strip(), nom.strip()
    if not faculte or not nom:
        raise Invalide("La faculté et le programme doivent avoir un nom.")
    faculte_id = c.scalar(sa.select(t.faculte.c.id).where(t.faculte.c.nom == faculte))
    if not faculte_id:
        faculte_id = t.nouvel_id()
        c.execute(t.faculte.insert().values(id=faculte_id, nom=faculte))
    p = t.programme.c
    if c.scalar(sa.select(p.id).where(p.faculte_id == faculte_id, p.nom == nom)):
        raise Conflit("Ce programme existe déjà.")
    ident = t.nouvel_id()
    simples = {k: REGLAGES[k] for k in ("passages", "sessions", "bareme", "lisa")}
    c.execute(
        t.programme.insert().values(
            id=ident, faculte_id=faculte_id, nom=nom, cree_le=t.maintenant(), **simples
        )
    )
    for table, cle in ((t.etape, "etapes"), (t.niveau, "niveaux")):
        for ordre, valeurs in enumerate(REGLAGES[cle]):
            c.execute(table.insert().values(id=t.nouvel_id(), programme_id=ident, ordre=ordre, **valeurs))
    c.execute(t.annee.insert(), [{"programme_id": ident, "nom": a} for a in REGLAGES["annees"]])
    return ident


def reglages(c: sa.Connection, programme_id: str) -> dict:
    p, e, n, a = t.programme.c, t.etape.c, t.niveau.c, t.annee.c
    simples = c.execute(
        sa.select(p.passages, p.sessions, p.bareme, p.lisa).where(p.id == programme_id)
    ).mappings()
    etapes = c.execute(sa.select(e.cle, e.nom).where(e.programme_id == programme_id).order_by(e.ordre))
    niveaux = c.execute(
        sa.select(n.cle, n.nom, n.couleur).where(n.programme_id == programme_id).order_by(n.ordre)
    )
    return dict(simples.one()) | {
        "etapes": [dict(r) for r in etapes.mappings()],
        "niveaux": [dict(r) for r in niveaux.mappings()],
        "annees": list(c.scalars(sa.select(a.nom).where(a.programme_id == programme_id).order_by(a.nom))),
    }


def lister(c: sa.Connection, acteur: Acteur) -> list[dict]:
    acteur.exiger_admin()
    p, f = t.programme.c, t.faculte.c
    nombre = (
        sa.select(sa.func.count())
        .where(t.ligne.c.programme_id == p.id, t.ligne.c.archive_le.is_(None))
        .scalar_subquery()
    )
    requete = (
        sa.select(p.id, p.nom, f.nom.label("faculte"), nombre.label("items"))
        .select_from(t.programme.join(t.faculte))
        .order_by(f.nom, p.nom)
    )
    return [dict(r) for r in c.execute(requete).mappings()]


def verifier(c: sa.Connection, programme_id: str) -> None:
    if not c.scalar(sa.select(t.programme.c.id).where(t.programme.c.id == programme_id)):
        raise Introuvable("Ce programme n'existe pas.")


def lire(c: sa.Connection, acteur: Acteur) -> dict:
    """Le programme suivi par l'acteur, sans les éléments archivés."""
    acteur.exiger("programme:lire")
    p = t.programme.c
    entete = c.execute(sa.select(p.id, p.nom).where(p.id == acteur.programme_id)).first()
    if not entete:
        raise Introuvable("Aucun programme n'est rattaché à ce compte.")

    colleges = defaultdict(list)
    lc = t.ligne_college.c
    for ligne_id, nom in c.execute(
        sa.select(lc.ligne_id, t.college.c.nom)
        .join(t.college, t.college.c.id == lc.college_id)
        .join(t.ligne, t.ligne.c.id == lc.ligne_id)
        .where(t.ligne.c.programme_id == entete.id)
        .order_by(lc.ligne_id, lc.rang)
    ):
        colleges[ligne_id].append(nom)

    items = defaultdict(list)
    li = t.ligne.c
    for r in c.execute(
        sa.select(li.id, li.module_id, li.numero, li.libelle, li.page_lisa)
        .where(li.programme_id == entete.id, li.archive_le.is_(None))
        .order_by(li.ordre, li.code_import)
    ):
        items[r.module_id].append(
            {
                "id": r.id,
                "numero": r.numero,
                "libelle": r.libelle,
                "page_lisa": r.page_lisa,
                "colleges": colleges[r.id],
            }
        )

    modules = defaultdict(list)
    m = t.module.c
    for r in c.execute(
        sa.select(m.id, m.semestre_id, m.numero, m.nom, m.teinte, m.ton)
        .where(m.programme_id == entete.id, m.archive_le.is_(None))
        .order_by(m.ordre, m.code)
    ).mappings():
        module = dict(r)
        modules[module.pop("semestre_id")].append(module | {"items": items[r.id]})

    s = t.semestre.c
    semestres = [
        {"id": r.id, "nom": r.nom, "modules": modules[r.id]}
        for r in c.execute(
            sa.select(s.id, s.nom)
            .where(s.programme_id == entete.id, s.archive_le.is_(None))
            .order_by(s.ordre, s.code)
        )
    ]
    return {"id": entete.id, "nom": entete.nom, "reglages": reglages(c, entete.id), "semestres": semestres}
