"""Import d'un programme : simuler, relire, appliquer.

L'avancement de chacun est attaché à l'identifiant d'une ligne. L'import doit donc retrouver la bonne
ligne, ne jamais en supprimer, et montrer tout ce qui pourrait faire changer des cases d'item.
Rien ne s'applique sans l'empreinte de la simulation relue.
"""

import hashlib
import json
from dataclasses import asdict, dataclass, field
from difflib import SequenceMatcher
from typing import Any

import sqlalchemy as sa

from tourniquet.acteur import Acteur
from tourniquet.base import schema as t
from tourniquet.erreurs import Conflit, Invalide
from tourniquet.programme import service
from tourniquet.programme.fichier import Contenu, lire

RESSEMBLANCE = 0.85


@dataclass
class Rapport:
    items: int = 0
    par_semestre: dict[str, int] = field(default_factory=dict)
    ajouts: list[dict] = field(default_factory=list)
    changements: list[dict] = field(default_factory=list)
    archivages: list[dict] = field(default_factory=list)
    retours: list[dict] = field(default_factory=list)
    # À relire de près : les cases cochées suivraient la ligne vers un autre intitulé ou numéro.
    identites: list[dict] = field(default_factory=list)
    # Un item retiré ressemble à un item ajouté : même item sous un autre code ?
    ressemblances: list[dict] = field(default_factory=list)
    # Corrigé à la main ici, et différent dans le nouveau fichier : la correction est gardée.
    corrections: list[dict] = field(default_factory=list)
    empreinte: str = ""

    @property
    def vide(self) -> bool:
        return not (self.ajouts or self.changements or self.archivages or self.retours)

    def dict(self) -> dict:
        return asdict(self) | {"vide": self.vide}


@dataclass
class _Operation:
    sorte: str
    code: str
    id: str | None  # vide : à créer
    valeurs: dict[str, Any]
    importe: dict[str, Any]
    ecrire: bool


def _etat(c: sa.Connection, programme_id: str) -> dict[str, dict[str, dict]]:
    """Contenu de la base, dans la même forme que le fichier."""
    codes_s, codes_m = {}, {}
    etat = {"semestre": {}, "module": {}, "ligne": {}}

    def garder(sorte, code, r, valeurs):
        etat[sorte][code] = {
            "id": r.id,
            "valeurs": valeurs,
            "importe": r.importe,
            "archive": r.archive_le is not None,
        }

    for r in c.execute(sa.select(t.semestre).where(t.semestre.c.programme_id == programme_id)):
        codes_s[r.id] = r.code
        garder("semestre", r.code, r, {"nom": r.nom, "ordre": r.ordre})
    for r in c.execute(sa.select(t.module).where(t.module.c.programme_id == programme_id)):
        codes_m[r.id] = r.code
        champs = {k: getattr(r, k) for k in ("numero", "nom", "ordre", "teinte", "ton")}
        garder("module", r.code, r, {"semestre": codes_s[r.semestre_id]} | champs)
    colleges: dict[str, list[str]] = {}
    lc = t.ligne_college.c
    for ligne_id, nom in c.execute(
        sa.select(lc.ligne_id, t.college.c.nom)
        .join(t.college, t.college.c.id == lc.college_id)
        .join(t.ligne, t.ligne.c.id == lc.ligne_id)
        .where(t.ligne.c.programme_id == programme_id)
        .order_by(lc.ligne_id, lc.rang)
    ):
        colleges.setdefault(ligne_id, []).append(nom)
    for r in c.execute(
        sa.select(t.ligne).where(t.ligne.c.programme_id == programme_id, t.ligne.c.type == "item")
    ):
        champs = {k: getattr(r, k) for k in ("ordre", "numero", "libelle", "page_lisa", "note_import")}
        garder(
            "ligne",
            r.code_import,
            r,
            {"module": codes_m[r.module_id]} | champs | {"colleges": colleges.get(r.id, [])},
        )
    return etat


def _retire_ici(ligne: dict) -> bool:
    """Retirée à la main : le dernier fichier la contenait encore."""
    return ligne["archive"] and bool(ligne["importe"])


def _fusion(ancien: dict, nouveau: dict, ecraser: bool, contenu: Contenu) -> tuple[dict, dict, dict]:
    """Valeurs retenues, champs changés, corrections manuelles que le fichier contredit."""
    valeurs, changes, corrections = {}, {}, {}
    for champ, voulu in nouveau.items():
        actuel, dernier = ancien["valeurs"][champ], ancien["importe"].get(champ)
        retenu = voulu
        # Un parent retiré par le fichier ne peut plus rien contenir.
        orphelin = (champ == "module" and actuel not in contenu.modules) or (
            champ == "semestre" and actuel not in contenu.semestres
        )
        # Sans valeurs d'un fichier précédent, rien ne distingue une correction : le fichier fait foi.
        if ancien["importe"] and actuel != voulu and actuel != dernier and not ecraser and not orphelin:
            retenu = actuel
            if voulu != dernier:
                corrections[champ] = {"ici": actuel, "fichier": voulu}
        valeurs[champ] = retenu
        if retenu != actuel:
            changes[champ] = {"avant": actuel, "apres": retenu}
    return valeurs, changes, corrections


def _ressemble(a: dict, b: dict) -> bool:
    if a["numero"] != b["numero"]:
        return False
    x, y = a["libelle"].casefold(), b["libelle"].casefold()
    return a["numero"] is not None or SequenceMatcher(None, x, y).ratio() >= RESSEMBLANCE


def _resume(code: str, v: dict) -> dict:
    return {"code": code, "module": v["module"], "numero": v["numero"], "libelle": v["libelle"]}


def _preparer(
    c: sa.Connection, programme_id: str, contenu: Contenu, rattachements: dict[str, str], ecraser: bool
) -> tuple[Rapport, list[_Operation], list[tuple[str, str]]]:
    etat = _etat(c, programme_id)
    rapport = Rapport(items=len(contenu.lignes))
    operations: list[_Operation] = []
    a_archiver: list[tuple[str, str]] = []

    for nouveau, ancien in rattachements.items():
        if nouveau not in contenu.lignes or ancien not in etat["ligne"]:
            raise Invalide(f"Rattachement impossible : {nouveau} vers {ancien}.")
    pris = set(rattachements.values())
    if len(pris) != len(rattachements):
        raise Invalide("Deux items du fichier sont rattachés à la même ligne.")

    fichier = {"semestre": contenu.semestres, "module": contenu.modules, "ligne": contenu.lignes}
    ajoutes, archives, ajoutes_ici = {}, {}, {}
    for sorte, entrees in fichier.items():
        vus = set()
        for code, voulu in entrees.items():
            source = rattachements.get(code) if sorte == "ligne" else None
            if source is None and not (sorte == "ligne" and code in pris):
                source = code
            ancien = etat[sorte].get(source) if source else None
            reference = {"sorte": sorte, "code": code}
            if ancien is None:
                operations.append(_Operation(sorte, code, None, voulu, voulu, True))
                rapport.ajouts.append(reference | (_resume(code, voulu) if sorte == "ligne" else voulu))
                if sorte == "ligne":
                    ajoutes[code] = voulu
                continue
            vus.add(source)
            if sorte == "ligne" and source == code and _retire_ici(ancien) and not ecraser:
                presence = {"présence": {"ici": "retiré", "fichier": "présent"}}
                rapport.corrections.append(reference | {"champs": presence})
                continue
            valeurs, changes, corrections = _fusion(ancien, voulu, ecraser, contenu)
            if source != code:
                changes["code"] = {"avant": source, "apres": code}
            ecrire = bool(changes) or ancien["archive"]
            if ecrire or ancien["importe"] != voulu:
                operations.append(_Operation(sorte, code, ancien["id"], valeurs, voulu, ecrire))
            if changes:
                rapport.changements.append(reference | {"champs": changes})
            if ancien["archive"]:
                rapport.retours.append(reference | {"nom": valeurs.get("libelle") or valeurs.get("nom")})
            if corrections:
                rapport.corrections.append(reference | {"champs": corrections})
            if sorte == "ligne" and changes.keys() & {"numero", "libelle"}:
                rapport.identites.append(
                    {"avant": _resume(source, ancien["valeurs"]), "apres": _resume(code, valeurs)}
                )
        for code, ancien in etat[sorte].items():
            garde = (
                sorte == "ligne" and not ancien["importe"] and ancien["valeurs"]["module"] in contenu.modules
            )
            if garde and code not in vus and not ancien["archive"]:
                ajoutes_ici[code] = ancien["valeurs"]
            elif code not in vus and not ancien["archive"]:
                a_archiver.append((sorte, ancien["id"]))
                v = ancien["valeurs"]
                rapport.archivages.append({"sorte": sorte} | (_resume(code, v) if sorte == "ligne" else v))
                if sorte == "ligne":
                    archives[code] = v

    for code, v in ajoutes.items():
        candidats = [_resume(a, w) for a, w in (archives | ajoutes_ici).items() if _ressemble(v, w)]
        if candidats:
            rapport.ressemblances.append({"nouveau": _resume(code, v), "anciens": candidats})

    for ligne in contenu.lignes.values():
        nom = contenu.semestres[contenu.modules[ligne["module"]]["semestre"]]["nom"]
        rapport.par_semestre[nom] = rapport.par_semestre.get(nom, 0) + 1

    # L'empreinte couvre l'état de départ et le résultat : elle change si l'un des deux a bougé.
    trace = [programme_id, etat, [asdict(o) for o in operations], a_archiver]
    rapport.empreinte = hashlib.sha256(json.dumps(trace, sort_keys=True).encode()).hexdigest()[:16]
    return rapport, operations, a_archiver


def simuler(
    c: sa.Connection,
    acteur: Acteur,
    programme_id: str,
    donnees: Any,
    rattachements: dict[str, str] | None = None,
    ecraser: bool = False,
) -> Rapport:
    """Ce que l'import changerait. `rattachements` : code du fichier vers code de la ligne existante."""
    acteur.exiger_admin()
    service.verifier(c, programme_id)
    return _preparer(c, programme_id, lire(donnees), rattachements or {}, ecraser)[0]


def appliquer(
    c: sa.Connection,
    acteur: Acteur,
    programme_id: str,
    donnees: Any,
    empreinte: str,
    rattachements: dict[str, str] | None = None,
    ecraser: bool = False,
) -> Rapport:
    """Applique exactement la simulation relue, dans la transaction en cours."""
    acteur.exiger_admin()
    service.verifier(c, programme_id)
    rapport, operations, a_archiver = _preparer(c, programme_id, lire(donnees), rattachements or {}, ecraser)
    if rapport.empreinte != empreinte:
        raise Conflit("Le programme ou le fichier a changé depuis la simulation. Relancez-la.")

    tables = {"semestre": t.semestre, "module": t.module, "ligne": t.ligne}
    maintenant = t.maintenant()
    ids = {
        "semestre": dict(
            c.execute(
                sa.select(t.semestre.c.code, t.semestre.c.id).where(t.semestre.c.programme_id == programme_id)
            ).all()
        ),
        "module": dict(
            c.execute(
                sa.select(t.module.c.code, t.module.c.id).where(t.module.c.programme_id == programme_id)
            ).all()
        ),
    }
    _liberer_codes(c, programme_id, operations)

    colleges = dict(c.execute(sa.select(t.college.c.nom, t.college.c.id)).all())
    for op in operations:
        table = tables[op.sorte]
        if not op.ecrire:
            c.execute(table.update().where(table.c.id == op.id).values(importe=op.importe))
            continue
        champs = dict(op.valeurs)
        noms = champs.pop("colleges", None)
        if op.sorte == "module":
            champs["semestre_id"] = ids["semestre"][champs.pop("semestre")]
        if op.sorte == "ligne":
            champs |= {"type": "item", "module_id": ids["module"][champs.pop("module")]}
        champs |= {"importe": op.importe, "archive_le": None}
        champs["code_import" if op.sorte == "ligne" else "code"] = op.code
        ident = op.id or t.nouvel_id()
        if op.id:
            c.execute(table.update().where(table.c.id == ident).values(champs))
        else:
            c.execute(table.insert().values(id=ident, programme_id=programme_id, **champs))
        if op.sorte != "ligne":
            ids[op.sorte][op.code] = ident
        else:
            ecrire_colleges(c, ident, noms, colleges)
    for sorte, ident in a_archiver:
        table = tables[sorte]
        # Ce que le dernier fichier ne contient plus n'a plus de valeurs importées.
        oubli = {"importe": {}} if sorte == "ligne" else {}
        c.execute(table.update().where(table.c.id == ident).values(archive_le=maintenant, **oubli))
    return rapport


def _liberer_codes(c: sa.Connection, programme_id: str, operations: list[_Operation]) -> None:
    """Deux lignes peuvent échanger leurs codes, et une ligne retirée garder celui d'une nouvelle."""
    li = t.ligne.c
    actuels = {
        r.id: r.code_import
        for r in c.execute(
            sa.select(li.id, li.code_import).where(li.programme_id == programme_id, li.type == "item")
        )
    }
    par_code = {code: ident for ident, code in actuels.items()}
    for op in operations:
        occupant = par_code.get(op.code)
        if op.sorte == "ligne" and occupant and occupant != op.id:
            c.execute(t.ligne.update().where(li.id == occupant).values(code_import=f"ancien:{occupant}"))


def ecrire_colleges(c, ligne_id: str, noms: list[str], connus: dict[str, str]) -> None:
    c.execute(t.ligne_college.delete().where(t.ligne_college.c.ligne_id == ligne_id))
    for rang, nom in enumerate(noms):
        if nom not in connus:
            connus[nom] = t.nouvel_id()
            c.execute(t.college.insert().values(id=connus[nom], nom=nom))
        c.execute(t.ligne_college.insert().values(ligne_id=ligne_id, college_id=connus[nom], rang=rang))
