"""Ce qu'un assistant peut demander. Chaque outil appelle les services du site, avec l'acteur de la clé."""

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Annotated, Literal

import sqlalchemy as sa
from pydantic import BaseModel, ConfigDict, Field

from tourniquet.acteur import Acteur
from tourniquet.base import schema as t
from tourniquet.erreurs import Introuvable, Invalide
from tourniquet.planning import service as planning
from tourniquet.profil import service as profil
from tourniquet.programme import sdd
from tourniquet.programme import service as programmes
from tourniquet.suivi import service as suivi

PAGE_MAX = 200
JOURS_MAX = 366


class Vue:
    """Le programme et le suivi de l'acteur, avec les calculs que le site fait à l'écran (`objectifs.js`)."""

    def __init__(self, c: sa.Connection, acteur: Acteur):
        self.programme = programmes.lire(c, acteur)
        self.reglages = profil.reglages(c, acteur)
        self.suivi = suivi.lire(c, acteur)
        self.planning = planning.lire(c, acteur)
        self.aujourdhui = t.jour_local(t.maintenant())
        self.prevus = {e["cle"]: e["passages"] for e in self.reglages["etapes"]}
        self.etapes = list(self.prevus)
        self.du_tour = [e["cle"] for e in self.reglages["etapes"] if not e["a_part"]]
        self.modules = [m | {"semestre": s} for s in self.programme["semestres"] for m in s["modules"]]
        self.lignes = {i["id"]: i | {"module": m} for m in self.modules for i in m["items"]}

    def faits(self, item: str, etape: str) -> list[date | None]:
        return self.suivi["etapes"].get(item, {}).get(etape, [])

    def tours(self, item: str) -> int:
        """Tours bouclés : une étape arrivée à son nombre de tours n'en retient plus aucun."""
        faits = {e: len(self.faits(item, e)) for e in self.du_tour}
        return min(self.reglages["passages"] if n >= self.prevus[e] else n for e, n in faits.items())

    def fin_du_tour(self, item: str, tour: int) -> date | None:
        """Jour de la dernière étape du tour ; rien si aucune n'est datée ou si le tour n'est pas fini."""
        if not tour or self.tours(item) < tour:
            return None
        jours = (self.faits(item, e)[min(tour, self.prevus[e]) - 1] for e in self.du_tour)
        return max((j for j in jours if j), default=None)

    def prevu_fait(self, seance: dict, item: str) -> bool:
        def recente(jours: list[date | None]) -> bool:
            return any(j and j >= seance["jour"] for j in jours)

        prevues = [e for e in self.etapes if e in seance["etapes"]]
        if not prevues:
            return recente([self.fin_du_tour(item, self.tours(item))])
        # Une étape arrivée à son nombre de tours n'a plus rien à valider.
        return all(recente(jours := self.faits(item, e)) or len(jours) >= self.prevus[e] for e in prevues)

    def cible(self, module: str) -> dict | None:
        """Prochain partiel du module et tours à y avoir faits."""
        for p in self.planning["partiels"]:  # déjà par date
            if p["jour"] > self.aujourdhui and module in p["modules"]:
                tours = min(p["modules"][module], self.reglages["passages"])
                return {"partiel": p["nom"], "jour": p["jour"], "tours_vises": tours}
        return None

    def semestre(self) -> str | None:
        """Celui choisi dans le profil, sinon celui du prochain partiel, sinon celui du dernier item vu."""
        if self.reglages["semestre"]:
            return self.reglages["semestre"]
        vises = {m for p in self.planning["partiels"] if p["jour"] > self.aujourdhui for m in p["modules"]}
        dernier = self.lignes.get(self.suivi["dernier"])
        modules = [m for m in self.modules if m["id"] in vises] or ([dernier["module"]] if dernier else [])
        return modules[0]["semestre"]["id"] if modules else None

    def court(self, item: str) -> dict:
        i = self.lignes[item]
        return {"id": item, "numero": i["numero"], "libelle": i["libelle"], "module": i["module"]["nom"]}


class Demande(BaseModel):
    model_config = ConfigDict(extra="forbid")


Ident = Annotated[str, Field(max_length=36)]


# --- Lire ---


def avancement(c, acteur: Acteur, _: Demande) -> dict:
    v = Vue(c, acteur)
    r, en_cours = v.reglages, v.semestre()
    semestres = []
    for s in v.programme["semestres"]:
        modules = []
        for m in s["modules"]:
            items = [i["id"] for i in m["items"]]
            tours = [v.tours(i) for i in items]
            cible = v.cible(m["id"])
            if cible:
                manquants = [max(0, cible["tours_vises"] - n) for n in tours]
                a_part = {
                    e: sum(max(0, v.prevus[e] - len(v.faits(i, e))) for i in items)
                    for e in v.etapes
                    if e not in v.du_tour
                }
                cible |= {"tours_restants": sum(manquants), "etapes_a_part_restantes": a_part}
            niveaux = defaultdict(int)
            for i in items:
                niveaux[v.suivi["niveaux"].get(i) or "non_evalue"] += 1
            modules.append(
                {
                    "id": m["id"],
                    "numero": m["numero"],
                    "nom": m["nom"],
                    "items": len(items),
                    "items_par_tours_finis": {n: tours.count(n) for n in sorted(set(tours))},
                    "etapes_faites": {
                        e: sum(min(len(v.faits(i, e)), v.prevus[e]) for i in items) for e in v.etapes
                    },
                    "maitrise": niveaux,
                    "prochain_partiel": cible,
                }
            )
        semestres.append({"nom": s["nom"], "en_cours": s["id"] == en_cours, "modules": modules})
    return {
        "aujourdhui": v.aujourdhui,
        "programme": v.programme["nom"],
        "tours_suivis": r["passages"],
        "etapes_d_un_tour": [
            {k: e[k] for k in ("cle", "nom", "passages")} for e in r["etapes"] if not e["a_part"]
        ],
        # Proposées à partir du tour `apres`, sans obligation.
        "etapes_a_part": [
            {k: e[k] for k in ("cle", "nom", "passages", "apres")} for e in r["etapes"] if e["a_part"]
        ],
        "niveaux_de_maitrise": [{"cle": n["cle"], "nom": n["nom"]} for n in r["niveaux"]],
        "semestres": semestres,
    }


class ChercherItems(Demande):
    texte: str = Field("", max_length=100, description="Mots du libellé, ou numéro exact de l'item")
    module: Ident | None = Field(None, description="Identifiant du module")
    niveau: str | None = Field(None, max_length=30, description="Clé du niveau, ou « non_evalue »")
    etape: str | None = Field(None, max_length=30, description="Étape à laquelle s'applique moins_de")
    moins_de: int | None = Field(
        None, ge=1, le=20, description="Items faits moins de N fois : cette étape, ou des tours entiers"
    )
    pas_vus_depuis: date | None = Field(None, description="Aucune étape datée de ce jour ou d'après")
    debut: int = Field(0, ge=0, description="Rang du premier résultat")
    nombre: int = Field(50, ge=1, le=PAGE_MAX)


def chercher_items(c, acteur: Acteur, d: ChercherItems) -> dict:
    v = Vue(c, acteur)
    if d.module and d.module not in {m["id"] for m in v.modules}:
        raise Introuvable("Ce module n'est pas dans le programme.")
    if d.etape and d.etape not in v.etapes:
        raise Introuvable(f"Étapes possibles : {', '.join(v.etapes)}.")
    niveaux = [n["cle"] for n in v.reglages["niveaux"]] + ["non_evalue"]
    if d.niveau and d.niveau not in niveaux:
        raise Introuvable(f"Niveaux possibles : {', '.join(niveaux)}.")
    mots = suivi.sans_accent(d.texte).split()

    def garde(ident: str, i: dict) -> bool:
        if d.module and i["module"]["id"] != d.module:
            return False
        libelle = suivi.sans_accent(i["libelle"])
        if mots and mots != [str(i["numero"])] and not all(m in libelle for m in mots):
            return False
        if d.niveau and (v.suivi["niveaux"].get(ident) or "non_evalue") != d.niveau:
            return False
        if d.moins_de and (len(v.faits(ident, d.etape)) if d.etape else v.tours(ident)) >= d.moins_de:
            return False
        jours = [j for e in v.etapes for j in v.faits(ident, e) if j]
        return not (d.pas_vus_depuis and any(j >= d.pas_vus_depuis for j in jours))

    trouves = [ident for ident, i in v.lignes.items() if garde(ident, i)]
    resultats = []
    for ident in trouves[d.debut : d.debut + d.nombre]:
        x = v.court(ident) | {
            "colleges": v.lignes[ident]["colleges"],
            "tours_finis": v.tours(ident),
            # Un jour vide : l'étape est faite, sans date connue.
            "etapes": {e: v.faits(ident, e) for e in v.etapes},
            "maitrise": v.suivi["niveaux"].get(ident),
        }
        if remarque := v.suivi["remarques"].get(ident):
            x["remarque"] = remarque
        resultats.append(x)
    return {"total": len(trouves), "resultats": resultats}


def lire_planning(c, acteur: Acteur, _: Demande) -> dict:
    v = Vue(c, acteur)
    noms = {m["id"]: m["nom"] for m in v.modules}
    p = v.planning
    return {
        "aujourdhui": v.aujourdhui,
        "partiels": [
            x | {"modules": [{"id": m, "nom": noms[m], "tours_vises": n} for m, n in x["modules"].items()]}
            for x in p["partiels"]
        ],
        "periodes": p["periodes"],
        "jours_des_ecos": [x["jour"] for x in p["ecos"]],
        "seances": [
            {k: s[k] for k in ("id", "titre", "jour", "etapes", "par_assistant")}
            | {"items": [v.court(i) | {"fait": v.prevu_fait(s, i)} for i in s["lignes"]]}
            for s in p["seances"]
        ],
        "rythmes_items_par_semaine": p["rythmes"],
        "types_de_periode": p["types"],
    }


class Activite(Demande):
    debut: date
    fin: date | None = Field(None, description="Aujourd'hui par défaut")


def activite(c, acteur: Acteur, d: Activite) -> dict:
    v = Vue(c, acteur)
    fin = d.fin or v.aujourdhui
    if not timedelta(0) <= fin - d.debut <= timedelta(days=JOURS_MAX):
        raise Invalide(f"Demande entre 1 et {JOURS_MAX} jours, dans l'ordre.")
    jours: dict = defaultdict(lambda: {"etapes": defaultdict(int), "tours_finis": 0})
    sans_date = 0
    for ident in v.lignes:
        for e in v.etapes:
            for j in v.faits(ident, e):
                sans_date += j is None
                if j and d.debut <= j <= fin:
                    jours[j]["etapes"][e] += 1
        for tour in range(1, v.tours(ident) + 1):
            j = v.fin_du_tour(ident, tour)
            if j and d.debut <= j <= fin:
                jours[j]["tours_finis"] += 1
    return {
        "debut": d.debut,
        "fin": fin,
        "jours_travailles": [{"jour": j} | jours[j] for j in sorted(jours)],
        "etapes_sans_date_en_tout": sans_date,
    }


def annales(c, acteur: Acteur, _: Demande) -> dict:
    v = Vue(c, acteur)
    noms = {m["id"]: m["nom"] for m in v.modules}
    r = v.reglages
    return {
        "annees_suivies": r["annees"],
        "sessions_par_annee": r["sessions"],
        "notes": [
            {"module": noms[a["module"]]} | {k: a[k] for k in ("annee", "session", "note", "bareme")}
            for a in v.suivi["annales"]
            if a["module"] in noms
        ],
    }


def bloc_notes(c, acteur: Acteur, _: Demande) -> dict:
    acteur.exiger(suivi.TEXTES)
    return {"notes": [{"le": n["cree_le"], "texte": n["texte"]} for n in suivi.lire(c, acteur)["notes"]]}


# --- Préparer ---

Remplace = Annotated[
    int | None,
    Field(
        ge=1,
        le=t.ENTIER_MAX,
        description="Identifiant à remplacer en entier ; absent, un nouvel élément est ajouté",
    ),
]


class Seance(Demande):
    titre: str = Field(max_length=planning.NOM_MAX, description="Court : il s'affiche sur l'accueil")
    jour: date
    items: list[Ident] = Field(
        min_length=1, max_length=planning.SEANCE_MAX, description="Identifiants, dans l'ordre voulu"
    )
    etapes: list[Annotated[str, Field(max_length=30)]] = Field(
        [], max_length=20, description="Clés d'étapes, une ou plusieurs ; vide, le tour entier"
    )
    remplace: Remplace = None


def prevoir_seance(c, acteur: Acteur, d: Seance) -> dict:
    return {"id": planning.noter_seance(c, acteur, d.titre, d.jour, d.items, d.etapes, d.remplace)}


class Vise(Demande):
    module: Ident
    tours: int = Field(ge=1, le=20)


class Partiel(Demande):
    nom: str = Field(max_length=planning.NOM_MAX)
    jour: date
    debut: date | None = Field(
        None,
        description="Premier jour des révisions ; absent, le lendemain du partiel d'avant s'il porte sur un "
        "autre semestre, sinon tout de suite",
    )
    modules: list[Vise] = Field(min_length=1, max_length=100, description="Tours visés par module")
    remplace: Remplace = None


def noter_partiel(c, acteur: Acteur, d: Partiel) -> dict:
    modules = {x.module: x.tours for x in d.modules}
    return {"id": planning.noter_partiel(c, acteur, d.nom, d.jour, modules, d.remplace, d.debut)}


class Periode(Demande):
    type: Literal[*planning.TYPES]
    debut: date
    fin: date
    rythme: str = Field(max_length=30, description="Clé d'un rythme rendu par lire_planning")
    remplace: Remplace = None


def noter_periode(c, acteur: Acteur, d: Periode) -> dict:
    return {"id": planning.noter_periode(c, acteur, d.type, d.debut, d.fin, d.rythme, d.remplace)}


class Rythme(Demande):
    rythme: str = Field(max_length=30, description="Clé d'un rythme rendu par lire_planning")
    items_par_semaine: int = Field(ge=1, le=planning.ITEMS_MAX)


def regler_rythme(c, acteur: Acteur, d: Rythme) -> dict:
    planning.regler_rythmes(c, acteur, {d.rythme: d.items_par_semaine})
    return {"fait": True}


RETIRER = {
    "seance": planning.retirer_seance,
    "partiel": planning.retirer_partiel,
    "periode": planning.retirer_periode,
}


class Retrait(Demande):
    genre: Literal[*RETIRER]
    id: int = Field(ge=1, le=t.ENTIER_MAX)
    retablir: bool = Field(False, description="Vrai : remet un élément retiré depuis moins d'un jour")


def retirer_du_planning(c, acteur: Acteur, d: Retrait) -> dict:
    RETIRER[d.genre](c, acteur, d.id, not d.retablir)
    return {"fait": True}


# --- Cocher ---


class Etape(Demande):
    item: Ident
    etape: str = Field(max_length=30, description="Clé de l'étape")
    tour: int = Field(ge=1, le=20, description="Le premier tour où cette étape n'est pas faite")
    jour: date | None = Field(None, description="Aujourd'hui par défaut")


def valider_etape(c, acteur: Acteur, d: Etape) -> dict:
    jour = d.jour or t.jour_local(t.maintenant())
    suivi.valider(c, acteur, d.item, d.etape, d.tour, jour)
    return {"fait": True}


class Maitrise(Demande):
    item: Ident
    niveau: str | None = Field(max_length=30, description="Clé du niveau ; vide pour ne plus évaluer")


def noter_maitrise(c, acteur: Acteur, d: Maitrise) -> dict:
    suivi.evaluer(c, acteur, d.item, d.niveau)
    return {"fait": True}


# --- Importer les SDD : administration, dans le programme de la personne ---


class ListeSdd(Demande):
    liste: str = Field(
        max_length=sdd.TEXTE_MAX,
        description="Un titre par module, « Module 3 », puis une SDD par ligne : « 14 - Constipation »",
    )


class ImportSdd(ListeSdd):
    empreinte: str = Field(max_length=64, description="Celle rendue par verifier_sdd pour cette même liste")


def _programme(acteur: Acteur) -> str:
    if not acteur.programme_id:
        raise Invalide("Ce compte n'a pas de programme.")
    return acteur.programme_id


def verifier_sdd(c, acteur: Acteur, d: ListeSdd) -> dict:
    return sdd.simuler(c, acteur, _programme(acteur), d.liste)


def importer_sdd(c, acteur: Acteur, d: ImportSdd) -> dict:
    return sdd.appliquer(c, acteur, _programme(acteur), d.liste, d.empreinte)


# --- Catalogue ---


@dataclass(frozen=True)
class Outil:
    action: Callable
    titre: str
    description: str
    portee: str
    demande: type[BaseModel] = Demande
    ecrit: bool = False
    remplace: bool = False  # peut changer ou retirer ce qui existe
    nom: str = field(init=False)

    def __post_init__(self):
        object.__setattr__(self, "nom", self.action.__name__)

    def decrire(self) -> dict:
        return {
            "name": self.nom,
            "title": self.titre,
            "description": self.description,
            "inputSchema": _sans_titres(self.demande.model_json_schema()),
            "annotations": {
                "readOnlyHint": not self.ecrit,
                "destructiveHint": self.remplace,
                "idempotentHint": not self.ecrit
                or self.demande in (Rythme, Retrait, Etape, Maitrise, ImportSdd),
                "openWorldHint": False,
            },
        }


def _sans_titres(schema):
    """Les titres que pydantic déduit des noms ne disent rien de plus."""
    if isinstance(schema, dict):
        return {k: _sans_titres(x) for k, x in schema.items() if not (k == "title" and isinstance(x, str))}
    return [_sans_titres(x) for x in schema] if isinstance(schema, list) else schema


_L, _P, _C = suivi.LIRE, planning.ECRIRE, suivi.ECRIRE
OUTILS = {
    o.nom: o
    for o in (
        Outil(
            avancement,
            "Avancement",
            "Où en est la personne : par semestre et par module, tours finis, étapes faites, maîtrise, "
            "prochain partiel, tours et étapes à part restants. Donne aussi la date du jour, "
            "les clés d'étapes et de niveaux. À appeler en premier.",
            _L,
        ),
        Outil(
            chercher_items,
            "Chercher des items",
            "Items du programme avec leur identifiant, leurs étapes datées et leur maîtrise. "
            "Les critères se cumulent.",
            _L,
            ChercherItems,
        ),
        Outil(
            lire_planning,
            "Planning",
            "Partiels, périodes (stage, vacances, révisions), rythmes, et séances avec ce qui y est fait.",
            _L,
        ),
        Outil(activite, "Activité", "Étapes et tours faits, jour par jour.", _L, Activite),
        Outil(annales, "Annales", "Notes d'annales, par module, année et session.", _L),
        Outil(bloc_notes, "Bloc-notes", "Notes personnelles du bloc-notes.", suivi.TEXTES),
        Outil(
            prevoir_seance,
            "Prévoir une séance",
            "Place des items un jour donné. La séance du jour s'affiche en haut de l'accueil. Ne pas y "
            "mettre un item déjà terminé. Plusieurs séances : un appel chacune.",
            _P,
            Seance,
            True,
            True,
        ),
        Outil(
            noter_partiel,
            "Noter un partiel",
            "Une date d'examen et les tours visés pour chaque module. Le site répartit alors le travail.",
            _P,
            Partiel,
            True,
            True,
        ),
        Outil(
            noter_periode,
            "Noter une période",
            "Stage, vacances ou révisions, avec le rythme de travail à y tenir.",
            _P,
            Periode,
            True,
            True,
        ),
        Outil(
            regler_rythme,
            "Régler un rythme",
            "Nombre maximal d'items par semaine pour un rythme.",
            _P,
            Rythme,
            True,
            True,
        ),
        Outil(
            retirer_du_planning,
            "Retirer du planning",
            "Retire une séance, un partiel ou une période. Se rétablit pendant un jour.",
            _P,
            Retrait,
            True,
            True,
        ),
        Outil(
            valider_etape,
            "Valider une étape",
            "Coche une étape d'un item, seulement si la personne dit l'avoir faite. "
            "Ne se retire que sur le site.",
            _C,
            Etape,
            True,
        ),
        Outil(
            noter_maitrise,
            "Noter la maîtrise",
            "Change le niveau de maîtrise d'un item, tel que la personne l'estime.",
            _C,
            Maitrise,
            True,
            True,
        ),
        Outil(
            verifier_sdd,
            "Vérifier une liste de SDD",
            "Dit ce qu'une liste de situations de départ (ECOS) changerait dans le programme, sans rien "
            "écrire : ajouts, retraits, libellés changés, SDD archivées, lignes ignorées. Pour un module "
            "cité, la liste remplace la sienne : elle doit être complète. Les autres ne changent pas.",
            sdd.IMPORTER,
            ListeSdd,
        ),
        Outil(
            importer_sdd,
            "Importer une liste de SDD",
            "Applique une liste passée par verifier_sdd, pour tous les étudiants du programme. Montre "
            "d'abord à la personne ce qui change, et attends son accord.",
            sdd.IMPORTER,
            ImportSdd,
            True,
            True,
        ),
    )
}


def permis(acteur: Acteur) -> list[Outil]:
    return [o for o in OUTILS.values() if acteur.peut(o.portee)]
