"""Partiels, périodes et rythmes d'une personne. Les objectifs s'en déduisent à l'écran."""

from collections import defaultdict
from datetime import date, timedelta

import sqlalchemy as sa

from tourniquet.acteur import Acteur
from tourniquet.base import schema as t
from tourniquet.erreurs import Introuvable, Invalide
from tourniquet.profil import service as profil
from tourniquet.suivi.service import ECRIRE, LIRE, marquer

# Types de période et rythme proposé pour chacun.
TYPES = {
    "stage": ("Stage", "moitie"),
    "vacances": ("Vacances", "aucun"),
    "revisions": ("Révisions", "renforce"),
}
ITEMS_MAX, NOM_MAX = 200, 60
HORIZON = timedelta(days=3 * 366)


def lire(c: sa.Connection, acteur: Acteur) -> dict:
    acteur.exiger(LIRE)
    moi, programme = acteur.utilisateur_id, acteur.programme_id
    p, pm, q, r = t.partiel.c, t.partiel_module.c, t.periode.c, t.rythme.c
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
        sa.select(p.id, p.nom, p.jour)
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
        "rythmes": _rythmes(c, acteur),
        "types": [{"cle": cle, "nom": nom, "rythme": rythme} for cle, (nom, rythme) in TYPES.items()],
    }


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


def _date(jour: date) -> date:
    if not date(2000, 1, 1) <= jour <= t.maintenant().date() + HORIZON:
        raise Invalide("Cette date n'est pas possible.")
    return jour


def _ecrire(c, acteur: Acteur, table: sa.Table, ident: int | None, valeurs: dict) -> int:
    """Ajoute une ligne à l'acteur, ou remplace une des siennes."""
    x = table.c
    if ident is None:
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
    c, acteur: Acteur, nom: str, jour: date, modules: dict[str, int], ident: int | None = None
) -> int:
    """Ajoute un partiel, ou remplace `ident`. `modules` : tours visés par identifiant de module."""
    acteur.exiger(ECRIRE)
    nom = nom.replace("\x00", "").strip()
    if not nom or len(nom) > NOM_MAX:
        raise Invalide(f"Donne un nom de {NOM_MAX} caractères au plus.")
    if not modules:
        raise Invalide("Choisis au moins un module.")
    m = t.module.c
    connus = c.scalars(
        sa.select(m.id).where(m.programme_id == acteur.programme_id, m.archive_le.is_(None))
    ).all()
    if not set(modules) <= set(connus):
        raise Introuvable("Un de ces modules n'est pas dans ton programme.")
    maximum = profil.reglages(c, acteur)["passages"]
    if any(not 1 <= n <= maximum for n in modules.values()):
        raise Invalide(f"Le nombre de tours visé doit être compris entre 1 et {maximum}.")
    ident = _ecrire(c, acteur, t.partiel, ident, {"nom": nom, "jour": _date(jour)})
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


def retirer_partiel(c, acteur: Acteur, ident: int, retire: bool = True) -> None:
    marquer(c, acteur, t.partiel, ident, retire)


def retirer_periode(c, acteur: Acteur, ident: int, retiree: bool = True) -> None:
    marquer(c, acteur, t.periode, ident, retiree)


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
