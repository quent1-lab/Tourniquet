"""Les données d'une personne dans un classeur Excel, y compris ce que ses réglages masquent."""

import io
from collections import defaultdict
from datetime import date

import sqlalchemy as sa
import xlsxwriter

from tourniquet.acteur import Acteur
from tourniquet.base import schema as t
from tourniquet.planning import service as planning

PORTEE = "suivi:lire"


def classeur(c: sa.Connection, acteur: Acteur) -> bytes:
    acteur.exiger(PORTEE)
    sortie = io.BytesIO()
    # Un texte saisi reste un texte : ni formule, ni lien fabriqué à l'ouverture.
    options = {"in_memory": True, "strings_to_formulas": False, "strings_to_urls": False}
    with xlsxwriter.Workbook(sortie, options) as livre:
        titre = livre.add_format({"bold": True, "bg_color": "#E3D4FB", "text_wrap": True, "valign": "top"})
        jour = livre.add_format({"num_format": "dd/mm/yyyy", "align": "left"})
        long = livre.add_format({"text_wrap": True, "valign": "top"})

        def feuille(nom: str, colonnes: list[tuple[str, int]], lignes: list[list]) -> None:
            f = livre.add_worksheet(nom)
            f.freeze_panes(1, 0)
            for x, (entete, largeur) in enumerate(colonnes):
                f.set_column(x, x, largeur)
                f.write_string(0, x, entete, titre)
            for y, ligne in enumerate(lignes, 1):
                for x, valeur in enumerate(ligne):
                    if isinstance(valeur, date):
                        f.write_datetime(y, x, valeur, jour)
                    elif isinstance(valeur, str) and valeur:
                        f.write_string(y, x, valeur, long)
                    elif valeur is not None and valeur != "":
                        f.write_number(y, x, valeur)
            f.autofilter(0, 0, max(len(lignes), 1), len(colonnes) - 1)

        feuille("Items", *_items(c, acteur))
        feuille("ECOS", *_ecos(c, acteur))
        feuille("Annales", *_annales(c, acteur))
        feuille("Planning", *_planning(c, acteur))
        feuille("Bloc-notes", *_notes(c, acteur))
        feuille("Historique maîtrise", *_historique(c, acteur))
    return sortie.getvalue()


def _suivi(c, acteur: Acteur, sorte: str):
    """Étapes des items ou des SDD, tours faits, dernier niveau et remarque, par ligne."""
    moi = acteur.utilisateur_id
    r, m, q, e = t.realisation.c, t.maitrise.c, t.remarque.c, t.etape.c
    etapes = c.execute(
        sa.select(e.id, e.nom, e.passages, e.notee)
        .where(e.programme_id == acteur.programme_id, e.type == sorte)
        .order_by(e.ordre)
    ).all()
    faits = {
        (x.ligne_id, x.etape_id, x.passage): x.fait_le or "fait"
        for x in c.execute(
            sa.select(r.ligne_id, r.etape_id, r.passage, r.fait_le).where(
                r.utilisateur_id == moi, r.etape_id.in_([x.id for x in etapes])
            )
        )
    }
    niveaux = dict(
        c.execute(
            sa.select(m.ligne_id, t.niveau.c.nom)
            .outerjoin(t.niveau, t.niveau.c.id == m.niveau_id)
            .where(m.utilisateur_id == moi)
            .order_by(m.id)
        ).all()
    )
    remarques = dict(c.execute(sa.select(q.ligne_id, q.texte).where(q.utilisateur_id == moi)).all())
    return etapes, faits, niveaux, remarques


def _ecos(c, acteur: Acteur):
    li, lm, m = t.ligne.c, t.ligne_module.c, t.module.c
    etapes, faits, niveaux, remarques = _suivi(c, acteur, "sdd")
    # Chaque étape a ses colonnes : jusqu'à son nombre de tours, ou à ce qui a été fait au-delà.
    tours = {e.id: max([e.passages] + [k[2] for k in faits if k[1] == e.id]) for e in etapes}
    r = t.realisation.c
    notes = {
        (x.ligne_id, x.etape_id, x.passage): x.note
        for x in c.execute(
            sa.select(r.ligne_id, r.etape_id, r.passage, r.note).where(
                r.utilisateur_id == acteur.utilisateur_id, r.note.is_not(None)
            )
        )
    }
    notees = [(e, p) for e in etapes if e.notee for p in range(1, tours[e.id] + 1)]
    modules = defaultdict(list)
    for ligne_id, nom in c.execute(
        sa.select(lm.ligne_id, m.nom)
        .join(t.module, m.id == lm.module_id)
        .where(lm.programme_id == acteur.programme_id)
        .order_by(m.ordre)
    ):
        modules[ligne_id].append(nom)
    touches = {k[0] for k in faits} | set(niveaux) | set(remarques)
    lignes = [
        [
            ", ".join(modules[x.id]),
            x.numero,
            x.libelle + (" (retirée du programme)" if x.archive_le else ""),
            *(faits.get((x.id, e.id, p)) for e in etapes for p in range(1, tours[e.id] + 1)),
            *(notes.get((x.id, e.id, p)) for e, p in notees),
            niveaux.get(x.id),
            remarques.get(x.id),
        ]
        for x in c.execute(
            sa.select(li.id, li.numero, li.libelle, li.archive_le)
            .where(li.programme_id == acteur.programme_id, li.type == "sdd")
            .order_by(li.numero)
        )
        if not x.archive_le or x.id in touches
    ]
    colonnes = [("Modules", 20), ("N°", 6), ("SDD", 50)]
    colonnes += [(f"{e.nom}, tour {p}", 14) for e in etapes for p in range(1, tours[e.id] + 1)]
    colonnes += [(f"{e.nom}, note {p}", 14) for e, p in notees]
    return [*colonnes, ("Maîtrise", 12), ("Remarque", 50)], lignes


def _items(c, acteur: Acteur):
    li, mo, s = t.ligne.c, t.module.c, t.semestre.c
    etapes, faits, niveaux, remarques = _suivi(c, acteur, "item")
    tours = max([e.passages for e in etapes] + [k[2] for k in faits])
    colleges = defaultdict(list)
    lc = t.ligne_college.c
    for ligne_id, nom in c.execute(
        sa.select(lc.ligne_id, t.college.c.nom)
        .join(t.college, t.college.c.id == lc.college_id)
        .order_by(lc.ligne_id, lc.rang)
    ):
        colleges[ligne_id].append(nom)

    touches = {k[0] for k in faits} | set(niveaux) | set(remarques)
    lignes = []
    for x in c.execute(
        sa.select(
            li.id, li.numero, li.libelle, li.archive_le, mo.nom.label("module"), s.nom.label("semestre")
        )
        .join(t.module, mo.id == li.module_id)
        .join(t.semestre, s.id == mo.semestre_id)
        .where(li.programme_id == acteur.programme_id)
        .order_by(s.ordre, mo.ordre, li.ordre, li.code_import)
    ):
        if x.archive_le and x.id not in touches:
            continue
        principal, *autres = colleges[x.id] or [""]
        lignes.append(
            [
                x.semestre,
                x.module,
                x.numero,
                x.libelle + (" (retiré du programme)" if x.archive_le else ""),
                principal,
                ", ".join(autres),
                *(faits.get((x.id, e.id, p)) for e in etapes for p in range(1, tours + 1)),
                niveaux.get(x.id),
                remarques.get(x.id),
            ]
        )
    colonnes = [("Semestre", 12), ("Module", 12), ("N°", 6), ("Item", 50), ("Collège", 24), ("Autres", 30)]
    colonnes += [(f"{e.nom}, tour {p}", 12) for e in etapes for p in range(1, tours + 1)]
    return [*colonnes, ("Maîtrise", 12), ("Remarque", 50)], lignes


def _annales(c, acteur: Acteur):
    a, m = t.note_annale.c, t.module.c
    lignes = c.execute(
        sa.select(m.nom, a.annee, a.session, a.note, a.bareme, a.cree_le)
        .join(t.module, m.id == a.module_id)
        .where(a.utilisateur_id == acteur.utilisateur_id, a.supprime_le.is_(None))
        .order_by(m.ordre, a.annee, a.session, a.id)
    )
    colonnes = [("Module", 14), ("Année", 12), ("Session", 9), ("Note", 8), ("Sur", 8), ("Saisie le", 12)]
    return colonnes, [[*x[:5], t.jour_local(x.cree_le)] for x in lignes]


def _planning(c, acteur: Acteur):
    x = planning.lire(c, acteur)
    types, rythmes = ({y["cle"]: y["nom"] for y in x[cle]} for cle in ("types", "rythmes"))
    modules = dict(c.execute(sa.select(t.module.c.id, t.module.c.nom)).all())
    lignes = [
        [
            "Partiel",
            p["nom"],
            p["jour"],
            None,
            None,
            ", ".join(f"{modules[m]} : {n} tour{'s' if n > 1 else ''}" for m, n in p["modules"].items()),
        ]
        for p in x["partiels"]
    ] + [[types[p["type"]], None, p["debut"], p["fin"], rythmes[p["rythme"]], None] for p in x["periodes"]]
    lignes += [["ECOS", None, e["jour"], None, None, None] for e in x["ecos"]]
    li = t.ligne.c
    noms = {
        x.id: str(x.numero or x.libelle)
        for x in c.execute(
            sa.select(li.id, li.numero, li.libelle).where(li.programme_id == acteur.programme_id)
        )
    }
    etapes = dict(
        c.execute(
            sa.select(t.etape.c.cle, t.etape.c.nom).where(t.etape.c.programme_id == acteur.programme_id)
        ).all()
    )
    for s in x["seances"]:
        prevues = ", ".join(etapes[e] for e in s["etapes"]) or "Tour entier"
        contenu = f"{prevues} : {', '.join(noms[i] for i in s['lignes'])}"
        lignes.append(["Séance", s["titre"], s["jour"], None, None, contenu])
    colonnes = [("Type", 12), ("Nom", 24), ("Du", 12), ("Au", 12), ("Rythme", 12), ("Tours visés, items", 50)]
    return colonnes, sorted(lignes, key=lambda ligne: ligne[2])


def _notes(c, acteur: Acteur):
    b = t.bloc_note.c
    lignes = c.execute(
        sa.select(b.cree_le, b.texte)
        .where(b.utilisateur_id == acteur.utilisateur_id, b.supprime_le.is_(None))
        .order_by(b.id.desc())
    )
    return [("Écrite le", 12), ("Note", 90)], [[t.jour_local(x.cree_le), x.texte] for x in lignes]


def _historique(c, acteur: Acteur):
    m, li = t.maitrise.c, t.ligne.c
    lignes = c.execute(
        sa.select(m.le, li.numero, li.libelle, t.niveau.c.nom)
        .join(t.ligne, li.id == m.ligne_id)
        .outerjoin(t.niveau, t.niveau.c.id == m.niveau_id)
        .where(m.utilisateur_id == acteur.utilisateur_id)
        .order_by(m.id)
    )
    colonnes = [("Le", 12), ("N°", 6), ("Item ou SDD", 60), ("Maîtrise", 16)]
    return colonnes, [[t.jour_local(x.le), x.numero, x.libelle, x.nom or "Plus évalué"] for x in lignes]
