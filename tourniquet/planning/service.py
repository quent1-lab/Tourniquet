"""Partiels, périodes, séances et rythmes d'une personne. Les objectifs s'en déduisent à l'écran."""

from collections import defaultdict
from collections.abc import Sequence
from datetime import date, timedelta

import sqlalchemy as sa

from tourniquet.acteur import Acteur
from tourniquet.base import schema as t
from tourniquet.erreurs import Introuvable, Invalide
from tourniquet.profil import service as profil
from tourniquet.suivi.service import LIRE, marquer, trouver_etape, verifier_place

ECRIRE = "planning:ecrire"
# Types de période et rythme proposé pour chacun.
TYPES = {
    "stage": ("Stage", "moitie"),
    "vacances": ("Vacances", "aucun"),
    "revisions": ("Révisions", "renforce"),
}
ITEMS_MAX, NOM_MAX, SEANCE_MAX = 200, 60, 50
HORIZON = timedelta(days=3 * 366)


def lire(c: sa.Connection, acteur: Acteur) -> dict:
    acteur.exiger(LIRE)
    moi, programme = acteur.utilisateur_id, acteur.programme_id
    p, pm, q, r = t.partiel.c, t.partiel_module.c, t.periode.c, t.rythme.c
    j = t.jour_ecos.c
    modules: dict = defaultdict(dict)
    for x in c.execute(
        sa.select(pm.partiel_id, pm.module_id, pm.tours)
        .join(t.partiel, p.id == pm.partiel_id)
        .join(t.module, t.module.c.id == pm.module_id)
        .where(p.utilisateur_id == moi, t.module.c.programme_id == programme, t.module.c.archive_le.is_(None))
        .order_by(t.module.c.ordre, t.module.c.code)
    ):
        modules[x.partiel_id][x.module_id] = x.tours
    partiels = c.execute(
        sa.select(p.id, p.nom, p.jour, p.debut)
        .where(p.utilisateur_id == moi, p.supprime_le.is_(None))
        .order_by(p.jour, p.id)
    ).mappings()
    periodes = c.execute(
        sa.select(q.id, q.type, q.debut, q.fin, r.cle.label("rythme"))
        .join(t.rythme, r.id == q.rythme_id)
        .where(q.utilisateur_id == moi, q.supprime_le.is_(None), r.programme_id == programme)
        .order_by(q.id)
    ).mappings()
    return {
        "partiels": [dict(x) | {"modules": modules[x["id"]]} for x in partiels],
        "periodes": [dict(x) for x in periodes],
        "seances": _seances(c, acteur),
        "ecos": [
            dict(x)
            for x in c.execute(
                sa.select(j.id, j.jour)
                .where(j.utilisateur_id == moi, j.supprime_le.is_(None))
                .order_by(j.jour, j.id)
            ).mappings()
        ],
        "rythmes": _rythmes(c, acteur),
        "types": [{"cle": cle, "nom": nom, "rythme": rythme} for cle, (nom, rythme) in TYPES.items()],
    }


def _seances(c, acteur: Acteur) -> list[dict]:
    s, sl, li, se, e = t.seance.c, t.seance_ligne.c, t.ligne.c, t.seance_etape.c, t.etape.c
    a_moi = (s.utilisateur_id == acteur.utilisateur_id, s.supprime_le.is_(None))
    lignes: dict = defaultdict(list)
    for seance_id, ligne_id in c.execute(
        sa.select(sl.seance_id, sl.ligne_id)
        .join(t.seance, s.id == sl.seance_id)
        .join(t.ligne, li.id == sl.ligne_id)
        .where(*a_moi, li.programme_id == acteur.programme_id, li.archive_le.is_(None))
        .order_by(sl.seance_id, sl.rang)
    ):
        lignes[seance_id].append(ligne_id)
    etapes: dict = defaultdict(list)
    for seance_id, cle in c.execute(
        sa.select(se.seance_id, e.cle)
        .join(t.seance, s.id == se.seance_id)
        .join(t.etape, e.id == se.etape_id)
        .where(*a_moi)
        .order_by(se.seance_id, e.ordre)
    ):
        etapes[seance_id].append(cle)
    seances = c.execute(
        sa.select(s.id, s.titre, s.jour, s.par_assistant).where(*a_moi).order_by(s.jour, s.id)
    ).mappings()
    # Une séance dont tous les items ont quitté le programme n'a plus rien à montrer.
    return [
        dict(x) | {"etapes": etapes[x["id"]], "lignes": lignes[x["id"]]} for x in seances if x["id"] in lignes
    ]


def _rythmes(c, acteur: Acteur) -> list[dict]:
    r, x = t.rythme.c, t.rythme_choisi.c
    return [
        dict(y)
        for y in c.execute(
            sa.select(r.cle, r.nom, sa.func.coalesce(x.par_semaine, r.par_semaine).label("items"))
            .outerjoin(
                t.rythme_choisi, sa.and_(x.rythme_id == r.id, x.utilisateur_id == acteur.utilisateur_id)
            )
            .where(r.programme_id == acteur.programme_id)
            .order_by(r.ordre)
        ).mappings()
    ]


def _nom(texte: str) -> str:
    texte = texte.replace("\x00", "").strip()
    if not texte or len(texte) > NOM_MAX:
        raise Invalide(f"Donne un nom de {NOM_MAX} caractères au plus.")
    return texte


def _date(jour: date) -> date:
    if not date(2000, 1, 1) <= jour <= t.maintenant().date() + HORIZON:
        raise Invalide("Cette date n'est pas possible.")
    return jour


def _ecrire(c, acteur: Acteur, table: sa.Table, ident: int | None, valeurs: dict) -> int:
    """Ajoute une ligne à l'acteur, ou remplace une des siennes."""
    x = table.c
    if ident is None:
        verifier_place(c, acteur, table)
        return c.execute(
            table.insert().values(utilisateur_id=acteur.utilisateur_id, **valeurs).returning(x.id)
        ).scalar_one()
    fait = c.execute(
        table.update()
        .where(x.id == ident, x.utilisateur_id == acteur.utilisateur_id, x.supprime_le.is_(None))
        .values(**valeurs)
    )
    if not fait.rowcount:
        raise Introuvable("Cet élément n'est plus dans ton planning.")
    return ident


def noter_partiel(
    c,
    acteur: Acteur,
    nom: str,
    jour: date,
    modules: dict[str, int],
    ident: int | None = None,
    debut: date | None = None,
) -> int:
    """Ajoute un partiel, ou remplace `ident`. `modules` : tours visés par identifiant de module.

    `debut` : premier jour de ses révisions. Sans lui, il se déduit des autres partiels.
    """
    acteur.exiger(ECRIRE)
    nom = _nom(nom)
    if not modules:
        raise Invalide("Choisis au moins un module.")
    if debut and _date(debut) >= jour:
        raise Invalide("Les révisions commencent avant le partiel.")
    m = t.module.c
    connus = c.scalars(
        sa.select(m.id).where(m.programme_id == acteur.programme_id, m.archive_le.is_(None))
    ).all()
    if not set(modules) <= set(connus):
        raise Introuvable("Un de ces modules n'est pas dans ton programme.")
    maximum = profil.reglages(c, acteur)["passages"]
    if any(not 1 <= n <= maximum for n in modules.values()):
        raise Invalide(f"Le nombre de tours visé doit être compris entre 1 et {maximum}.")
    ident = _ecrire(c, acteur, t.partiel, ident, {"nom": nom, "jour": _date(jour), "debut": debut})
    c.execute(t.partiel_module.delete().where(t.partiel_module.c.partiel_id == ident))
    c.execute(
        t.partiel_module.insert(),
        [{"partiel_id": ident, "module_id": x, "tours": n} for x, n in modules.items()],
    )
    return ident


def noter_periode(
    c, acteur: Acteur, type_: str, debut: date, fin: date, rythme: str, ident: int | None = None
) -> int:
    acteur.exiger(ECRIRE)
    if type_ not in TYPES:
        raise Invalide("Ce type de période n'existe pas.")
    if fin < debut:
        raise Invalide("La fin vient après le début.")
    r = t.rythme.c
    rythme_id = c.scalar(sa.select(r.id).where(r.programme_id == acteur.programme_id, r.cle == rythme))
    if not rythme_id:
        raise Introuvable("Ce rythme n'existe pas.")
    valeurs = {"type": type_, "debut": _date(debut), "fin": _date(fin), "rythme_id": rythme_id}
    return _ecrire(c, acteur, t.periode, ident, valeurs)


def noter_seance(
    c, acteur: Acteur, titre: str, jour: date, lignes: list[str], etapes: Sequence[str] = (), ident=None
) -> int:
    """Prévoit des items un jour donné, ou remplace la séance `ident`. Sans étape : le tour entier."""
    acteur.exiger(ECRIRE)
    lignes = list(dict.fromkeys(lignes))
    if not 1 <= len(lignes) <= SEANCE_MAX:
        raise Invalide(f"Choisis entre 1 et {SEANCE_MAX} items.")
    li = t.ligne.c
    connues = c.scalar(
        sa.select(sa.func.count()).where(
            li.id.in_(lignes),
            li.programme_id == acteur.programme_id,
            li.type == "item",
            li.archive_le.is_(None),
        )
    )
    if connues != len(lignes):
        raise Introuvable("Un de ces items n'est pas dans ton programme.")
    prevues = [trouver_etape(c, acteur, cle) for cle in dict.fromkeys(etapes)]
    valeurs = {"titre": _nom(titre), "jour": _date(jour)}
    if ident is None:
        valeurs["par_assistant"] = acteur.origine == "assistant"
    ident = _ecrire(c, acteur, t.seance, ident, valeurs)
    c.execute(t.seance_ligne.delete().where(t.seance_ligne.c.seance_id == ident))
    c.execute(
        t.seance_ligne.insert(),
        [{"seance_id": ident, "ligne_id": x, "rang": n} for n, x in enumerate(lignes)],
    )
    c.execute(t.seance_etape.delete().where(t.seance_etape.c.seance_id == ident))
    if prevues:
        c.execute(t.seance_etape.insert(), [{"seance_id": ident, "etape_id": x} for x in prevues])
    return ident


def noter_ecos(c, acteur: Acteur, jour: date, ident: int | None = None) -> int:
    """Indique le jour des ECOS. Il se voit au calendrier, sans rien changer aux objectifs ni au rythme."""
    acteur.exiger(ECRIRE)
    return _ecrire(c, acteur, t.jour_ecos, ident, {"jour": _date(jour)})


def retirer_ecos(c, acteur: Acteur, ident: int, retire: bool = True) -> None:
    marquer(c, acteur, t.jour_ecos, ident, retire, ECRIRE)


def retirer_seance(c, acteur: Acteur, ident: int, retiree: bool = True) -> None:
    marquer(c, acteur, t.seance, ident, retiree, ECRIRE)


def retirer_partiel(c, acteur: Acteur, ident: int, retire: bool = True) -> None:
    marquer(c, acteur, t.partiel, ident, retire, ECRIRE)


def retirer_periode(c, acteur: Acteur, ident: int, retiree: bool = True) -> None:
    marquer(c, acteur, t.periode, ident, retiree, ECRIRE)


def regler_rythmes(c, acteur: Acteur, items: dict[str, int]) -> None:
    """Items par semaine au plus, par rythme. Une valeur égale à celle du programme n'est pas gardée."""
    acteur.exiger(ECRIRE)
    r, x = t.rythme.c, t.rythme_choisi.c
    connus = {
        y.cle: y
        for y in c.execute(
            sa.select(r.id, r.cle, r.par_semaine).where(
                r.programme_id == acteur.programme_id, r.par_semaine > 0
            )
        )
    }
    if not set(items) <= set(connus):
        raise Introuvable("Ce rythme ne se règle pas.")
    if any(not 1 <= n <= ITEMS_MAX for n in items.values()):
        raise Invalide(f"Ce nombre doit être compris entre 1 et {ITEMS_MAX}.")
    for cle, n in items.items():
        rythme = connus[cle]
        c.execute(
            t.rythme_choisi.delete().where(
                x.utilisateur_id == acteur.utilisateur_id, x.rythme_id == rythme.id
            )
        )
        if n != rythme.par_semaine:
            c.execute(
                t.rythme_choisi.insert().values(
                    utilisateur_id=acteur.utilisateur_id, rythme_id=rythme.id, par_semaine=n
                )
            )
