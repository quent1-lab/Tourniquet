"""Situations de départ (SDD) des ECOS : une liste collée, relue, puis appliquée.

Une SDD se reconnaît à son numéro : l'avancement de chacun la suit, même si son libellé change ou si elle
passe d'un module à l'autre. Elle peut être dans plusieurs modules, avec un seul suivi. Seuls les modules
présents dans la liste changent ; une SDD qui n'est plus dans aucun module est archivée, jamais effacée.
"""

import hashlib
import json
import re

import sqlalchemy as sa

from tourniquet.acteur import Acteur
from tourniquet.base import schema as t
from tourniquet.erreurs import Conflit, Invalide
from tourniquet.programme import service

IMPORTER = "sdd:importer"
TEXTE_MAX = 200_000
LIBELLE_MAX = 500
_MODULE = re.compile(r"^\D{0,40}?\bmodule\s+(\d{1,3})\b\W*$", re.IGNORECASE)
_SDD = re.compile(r"^\W*(\d{1,4})(?:\s*[-–—.:)]+\s*|\s+)(\S.*)$")


def lire_liste(texte: str) -> tuple[dict[int, dict[int, str]], list[str]]:
    """{ numéro du module: { numéro: libellé } } et les lignes laissées de côté.

    Un titre « Module 3 », puis une SDD par ligne : « 14 - Émission de sang par la bouche ».
    """
    if len(texte) > TEXTE_MAX:
        raise Invalide("Cette liste est trop longue.")
    modules: dict[int, dict[int, str]] = {}
    libelles: dict[int, str] = {}
    ignorees, courant = [], None
    for brute in texte.replace("\x00", "").splitlines():
        ligne = " ".join(brute.split())
        if not ligne:
            continue
        if titre := _MODULE.match(ligne):
            courant = modules.setdefault(int(titre[1]), {})
            continue
        trouve = _SDD.match(ligne)
        if not trouve:
            ignorees.append(ligne[:200])
            continue
        if courant is None:
            raise Invalide("Commence par un titre de module, par exemple « Module 3 ».")
        numero, libelle = int(trouve[1]), trouve[2].strip()
        if len(libelle) > LIBELLE_MAX:
            raise Invalide(f"SDD {numero} : le libellé dépasse {LIBELLE_MAX} caractères.")
        if libelles.setdefault(numero, libelle) != libelle:
            raise Invalide(f"SDD {numero} : deux libellés, « {libelles[numero]} » et « {libelle} ».")
        courant[numero] = libelle
    # Un titre sans rien dessous annonce une liste à venir : il ne vide pas le module.
    modules = {m: liste for m, liste in modules.items() if liste}
    if not modules:
        raise Invalide("Aucune SDD trouvée. Une par ligne : « 14 - Émission de sang par la bouche ».")
    return modules, ignorees


def _preparer(c, programme_id: str, texte: str) -> tuple[dict, dict, dict, dict]:
    voulues, ignorees = lire_liste(texte)
    m, li, lm = t.module.c, t.ligne.c, t.ligne_module.c
    par_numero: dict[int, list] = {}
    for r in c.execute(
        sa.select(m.id, m.numero, m.nom).where(m.programme_id == programme_id, m.archive_le.is_(None))
    ):
        par_numero.setdefault(r.numero, []).append(r)
    for numero in voulues:
        if len(par_numero.get(numero, [])) != 1:
            raise Invalide(f"Le module {numero} n'est pas dans ce programme.")
    modules = {numero: par_numero[numero][0] for numero in voulues}

    connues = {
        r.numero: r
        for r in c.execute(
            sa.select(li.id, li.numero, li.libelle, li.archive_le).where(
                li.programme_id == programme_id, li.type == "sdd"
            )
        )
    }
    liens: dict[str, dict[int, int]] = {}
    for module_id, numero, ordre in c.execute(
        sa.select(lm.module_id, li.numero, lm.ordre)
        .join(t.ligne, li.id == lm.ligne_id)
        .where(lm.programme_id == programme_id)
        .order_by(lm.ordre)
    ):
        liens.setdefault(module_id, {})[numero] = ordre

    libelles = {n: texte for liste in voulues.values() for n, texte in liste.items()}
    changes = {x.id for x in modules.values()}
    ailleurs = {n for ident, liste in liens.items() if ident not in changes for n in liste}
    restent = ailleurs | set(libelles)
    rapport = {
        "sdd": len(libelles),
        "modules": [
            {
                "nom": modules[n].nom,
                "sdd": len(liste),
                "ajouts": [x for x in liste if x not in liens.get(modules[n].id, {})],
                "retraits": [x for x in liens.get(modules[n].id, {}) if x not in liste],
            }
            for n, liste in voulues.items()
        ],
        # À relire : les cases cochées restent sur ce numéro.
        "renommees": [
            {"numero": n, "avant": connues[n].libelle, "apres": x}
            for n, x in libelles.items()
            if n in connues and connues[n].libelle != x
        ],
        "archivees": [
            {"numero": n, "libelle": r.libelle}
            for n, r in sorted(connues.items())
            if r.archive_le is None and n not in restent
        ],
        "ignorees": ignorees,
    }
    ordres = {n: {x: rang for rang, x in enumerate(liste)} for n, liste in voulues.items()}
    rapport["vide"] = (
        not (rapport["renommees"] or rapport["archivees"])
        and all(ordres[n] == liens.get(modules[n].id, {}) for n in voulues)
        and all(connues[n].archive_le is None for n in libelles if n in connues)
    )
    trace = [
        programme_id,
        {n: [r.libelle, r.archive_le is None] for n, r in connues.items()},
        liens,
        {modules[n].id: liste for n, liste in voulues.items()},
    ]
    rapport["empreinte"] = hashlib.sha256(json.dumps(trace, sort_keys=True).encode()).hexdigest()[:16]
    return rapport, {modules[n].id: liste for n, liste in ordres.items()}, libelles, connues


def simuler(c: sa.Connection, acteur: Acteur, programme_id: str, texte: str) -> dict:
    acteur.exiger_admin(IMPORTER)
    service.verifier(c, programme_id)
    return _preparer(c, programme_id, texte)[0]


def appliquer(c: sa.Connection, acteur: Acteur, programme_id: str, texte: str, empreinte: str) -> dict:
    """Applique exactement la simulation relue, dans la transaction en cours."""
    acteur.exiger_admin(IMPORTER)
    service.verifier(c, programme_id)
    rapport, modules, libelles, connues = _preparer(c, programme_id, texte)
    if rapport["empreinte"] != empreinte:
        raise Conflit("Le programme ou la liste a changé depuis la vérification. Vérifie de nouveau.")
    li, lm = t.ligne.c, t.ligne_module.c
    ids = {n: r.id for n, r in connues.items()}
    for numero, libelle in libelles.items():
        if numero in ids:
            c.execute(t.ligne.update().where(li.id == ids[numero]).values(libelle=libelle, archive_le=None))
            continue
        ids[numero] = t.nouvel_id()
        c.execute(
            t.ligne.insert().values(
                id=ids[numero],
                programme_id=programme_id,
                type="sdd",
                code_import=f"{t.CODE_SDD}{numero}",
                ordre=numero,
                numero=numero,
                libelle=libelle,
                importe={},
            )
        )
    c.execute(t.ligne_module.delete().where(lm.module_id.in_(modules)))
    c.execute(
        t.ligne_module.insert(),
        [
            {"ligne_id": ids[n], "module_id": module, "programme_id": programme_id, "ordre": rang}
            for module, liste in modules.items()
            for n, rang in liste.items()
        ],
    )
    if rapport["archivees"]:
        retirees = [ids[x["numero"]] for x in rapport["archivees"]]
        c.execute(t.ligne.update().where(li.id.in_(retirees)).values(archive_le=t.maintenant()))
    return rapport
