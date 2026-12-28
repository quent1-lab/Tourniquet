"""Corriger le programme item par item. Vaut pour tout le monde ; l'avancement suit la ligne.

`ligne.importe` garde les valeurs du dernier fichier : un import retrouve ainsi ce qui a été corrigé ou retiré
ici. Il est vide pour un item ajouté à la main, que l'import laisse en place.
"""

import sqlalchemy as sa

from tourniquet.acteur import Acteur
from tourniquet.base import schema as t
from tourniquet.erreurs import Conflit, Introuvable
from tourniquet.programme.fichier import lire_item
from tourniquet.programme.importation import ecrire_colleges


def _ligne(c, ligne_id: str):
    r = c.execute(sa.select(t.ligne).where(t.ligne.c.id == ligne_id, t.ligne.c.type == "item")).first()
    if not r:
        raise Introuvable("Cet item n'existe pas.")
    return r


def _module(c, module_id: str, programme_id: str | None):
    """Un module montré à l'écran : ni lui ni son semestre ne sont archivés."""
    m, s = t.module.c, t.semestre.c
    r = c.execute(
        sa.select(m.id, m.code)
        .join(t.semestre, s.id == m.semestre_id)
        .where(
            m.id == module_id, m.programme_id == programme_id, m.archive_le.is_(None), s.archive_le.is_(None)
        )
    ).first()
    if not r:
        raise Introuvable("Ce module n'existe plus dans le programme.")
    return r


def _a_la_fin(c, module_id: str) -> int:
    li = t.ligne.c
    return (
        c.scalar(sa.select(sa.func.coalesce(sa.func.max(li.ordre), 0)).where(li.module_id == module_id)) + 1
    )


def _colleges(c, ligne_id: str, noms: list[str]) -> None:
    connus = dict(c.execute(sa.select(t.college.c.nom, t.college.c.id)).all())
    ecrire_colleges(c, ligne_id, noms, connus)


def corriger(c: sa.Connection, acteur: Acteur, ligne_id: str, module_id: str, valeurs: dict) -> None:
    acteur.exiger_admin()
    r = _ligne(c, ligne_id)
    if r.archive_le:
        raise Conflit("Cet item a été retiré du programme.")
    module = _module(c, module_id, r.programme_id)
    champs = lire_item(valeurs, "Item")
    noms = champs.pop("colleges")
    if module.id != r.module_id:
        # De retour dans le module du fichier, il y reprend sa place ; ailleurs, il va à la fin.
        origine = r.importe.get("module") == module.code
        champs |= {"module_id": module.id}
        champs["ordre"] = r.importe["ordre"] if origine else _a_la_fin(c, module.id)
    c.execute(t.ligne.update().where(t.ligne.c.id == ligne_id).values(champs))
    _colleges(c, ligne_id, noms)


def ajouter(c: sa.Connection, acteur: Acteur, module_id: str, valeurs: dict) -> str:
    acteur.exiger_admin()
    _module(c, module_id, acteur.programme_id)
    champs, ident = lire_item(valeurs, "Item"), t.nouvel_id()
    noms = champs.pop("colleges")
    c.execute(
        t.ligne.insert().values(
            id=ident,
            programme_id=acteur.programme_id,
            type="item",
            module_id=module_id,
            code_import=f"ici:{ident}",
            ordre=_a_la_fin(c, module_id),
            importe={},
            **champs,
        )
    )
    _colleges(c, ident, noms)
    return ident


def retirer(c: sa.Connection, acteur: Acteur, ligne_id: str) -> None:
    acteur.exiger_admin()
    if not _ligne(c, ligne_id).archive_le:
        c.execute(t.ligne.update().where(t.ligne.c.id == ligne_id).values(archive_le=t.maintenant()))


def remettre(c: sa.Connection, acteur: Acteur, ligne_id: str) -> None:
    acteur.exiger_admin()
    r = _ligne(c, ligne_id)
    _module(c, r.module_id, r.programme_id)
    c.execute(t.ligne.update().where(t.ligne.c.id == ligne_id).values(archive_le=None))


def retires(c: sa.Connection, acteur: Acteur) -> list[dict]:
    """Items archivés dont le module existe encore : ceux qu'on peut remettre."""
    acteur.exiger_admin()
    li, m, s = t.ligne.c, t.module.c, t.semestre.c
    requete = (
        sa.select(li.id, li.numero, li.libelle, m.nom.label("module"))
        .join(t.module, m.id == li.module_id)
        .join(t.semestre, s.id == m.semestre_id)
        .where(
            li.programme_id == acteur.programme_id,
            li.archive_le.is_not(None),
            m.archive_le.is_(None),
            s.archive_le.is_(None),
        )
        .order_by(li.archive_le.desc(), li.id)
    )
    return [dict(r) for r in c.execute(requete).mappings()]
