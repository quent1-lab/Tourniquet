"""Réglages personnels. Seuls les écarts aux valeurs communes du programme sont enregistrés.

Rien n'est effacé quand un réglage masque un tour, une étape ou une année : tout revient avec lui.
"""

import re

import sqlalchemy as sa

from tourniquet.acteur import Acteur
from tourniquet.base import schema as t
from tourniquet.erreurs import Conflit, Introuvable, Invalide
from tourniquet.programme import service as programmes

LIRE, ECRIRE = "suivi:lire", "reglages:ecrire"
# Les couleurs de chaque style sont dans `statique/css/styles.css`. Le premier vaut par défaut.
STYLES = {"lilas": "Lilas", "ocean": "Océan", "peche": "Pêche", "sauge": "Sauge", "nuit": "Nuit"}
PASSAGES_MAX, SESSIONS_MAX = 8, 4

ENVOYEES = ("cle", "nom", "passages", "notee", "a_part", "apres")  # d'une étape, à l'écran


def _ecarts(c, acteur: Acteur) -> tuple[dict, set[str], dict[str, bool], dict[str, int]]:
    moi, programme = acteur.utilisateur_id, acteur.programme_id
    r, m, a, s = t.reglage.c, t.etape_masquee.c, t.annee_choisie.c, t.semestre.c
    simples = c.execute(
        sa.select(r.sessions, s.id.label("semestre"))
        .outerjoin(t.semestre, sa.and_(s.id == r.semestre_id, s.archive_le.is_(None)))
        .where(r.utilisateur_id == moi, r.programme_id == programme)
    ).mappings()
    masquees = c.scalars(
        sa.select(t.etape.c.cle)
        .join(t.etape_masquee, m.etape_id == t.etape.c.id)
        .where(m.utilisateur_id == moi, t.etape.c.programme_id == programme)
    )
    annees = c.execute(sa.select(a.nom, a.suivie).where(a.utilisateur_id == moi, a.programme_id == programme))
    g, e = t.etape_reglee.c, t.etape.c
    tours = c.execute(
        sa.select(e.cle, g.passages, g.apres)
        .join(t.etape_reglee, g.etape_id == e.id)
        .where(g.utilisateur_id == moi, e.programme_id == programme)
    )
    reglees = {
        x["cle"]: {k: x[k] for k in ("passages", "apres") if x[k] is not None} for x in tours.mappings()
    }
    return dict(simples.first() or {}), set(masquees), dict(annees.all()), reglees


def _etapes(communs: list[dict], masquees: set[str], reglees: dict[str, dict]) -> list[dict]:
    """Les étapes du programme, avec les nombres de la personne.

    Si elle ne suit que des étapes comptées à part, ce sont elles qui font le tour.
    """
    seules = all(e["a_part"] for e in communs if e["cle"] not in masquees)
    return [
        e
        | reglees.get(e["cle"], {})
        | {"suivie": e["cle"] not in masquees, "a_part": e["a_part"] and not seules}
        for e in communs
    ]


def _plus_grand(etapes: list[dict]) -> int:
    """Le nombre de tours prévus : celui de l'étape du tour qui en demande le plus."""
    return max(e["passages"] for e in etapes if e["suivie"] and not e["a_part"])


def tours_par_etape(c: sa.Connection, acteur: Acteur) -> dict[str, int]:
    """Tours prévus pour chaque étape, des items et des ECOS, masquées comprises."""
    communs = programmes.reglages(c, acteur.programme_id)
    _, masquees, _, tours = _ecarts(c, acteur)
    toutes = communs["etapes"] + communs["etapes_ecos"]
    return {e["cle"]: e["passages"] for e in _etapes(toutes, masquees, tours)}


def _suivante(annee: str) -> str | None:
    """L'année universitaire d'après, si elle a commencé."""
    trouve = re.fullmatch(r"(\d{4})-(\d{4})", annee)
    if not trouve or int(trouve[2]) > t.maintenant().year:
        return None
    return f"{trouve[2]}-{int(trouve[2]) + 1}"


def lire(c: sa.Connection, acteur: Acteur) -> dict:
    """Tous les choix possibles et ce qui est retenu, pour la page des réglages."""
    acteur.exiger(LIRE)
    communs = programmes.reglages(c, acteur.programme_id)
    simples, masquees, annees, tours = _ecarts(c, acteur)
    etapes = _etapes(communs["etapes"], masquees, tours)
    ecos = _etapes(communs["etapes_ecos"], set(), tours)
    toutes = {a: True for a in communs["annees"]} | annees
    if toutes and (suivante := _suivante(max(toutes))):
        toutes[suivante] = False
    s = t.semestre.c
    semestres = c.execute(
        sa.select(s.id, s.nom)
        .where(s.programme_id == acteur.programme_id, s.archive_le.is_(None))
        .order_by(s.ordre, s.code)
    )
    return {
        "styles": [{"cle": cle, "nom": nom} for cle, nom in STYLES.items()],
        "passages": _plus_grand(etapes),
        "passages_max": PASSAGES_MAX,
        "sessions": simples.get("sessions") or communs["sessions"],
        "sessions_max": SESSIONS_MAX,
        "semestre": simples.get("semestre"),
        "semestres": [dict(r) for r in semestres.mappings()],
        "etapes": etapes,
        "etapes_ecos": ecos,
        "annees": [{"nom": a, "suivie": toutes[a]} for a in sorted(toutes)],
    }


def reglages(c: sa.Connection, acteur: Acteur) -> dict:
    """Les réglages qui s'appliquent à l'acteur : ceux du programme, corrigés de ses écarts."""
    acteur.exiger(LIRE)
    communs = programmes.reglages(c, acteur.programme_id)
    simples, masquees, annees, tours = _ecarts(c, acteur)
    etapes = _etapes(communs["etapes"], masquees, tours)
    ecos = _etapes(communs["etapes_ecos"], set(), tours)
    retenues = {a: True for a in communs["annees"]} | annees
    communs.pop("etapes_ecos")
    return communs | {
        "passages": _plus_grand(etapes),
        "sessions": simples.get("sessions") or communs["sessions"],
        "semestre": simples.get("semestre"),
        "etapes": [{k: e[k] for k in ENVOYEES} for e in etapes if e["suivie"]],
        "ecos": {
            "passages": _plus_grand(ecos),
            "etapes": [{k: e[k] for k in ENVOYEES} for e in ecos],
        },
        "annees": sorted(a for a, suivie in retenues.items() if suivie),
    }


def choisir_style(c: sa.Connection, acteur: Acteur, style: str) -> None:
    acteur.exiger(ECRIRE)
    if style not in STYLES:
        raise Invalide("Ce style n'existe pas.")
    c.execute(t.utilisateur.update().where(t.utilisateur.c.id == acteur.utilisateur_id).values(style=style))


def commencer(c: sa.Connection, acteur: Acteur) -> None:
    """« Tu en es où ? » a eu sa réponse, même vide : l'écran ne s'impose plus."""
    acteur.exiger(ECRIRE)
    u = t.utilisateur.c
    c.execute(
        t.utilisateur.update()
        .where(u.id == acteur.utilisateur_id, u.depart_le.is_(None))
        .values(depart_le=t.maintenant())
    )


def regler(c: sa.Connection, acteur: Acteur, **valeurs) -> None:
    """Change un ou plusieurs réglages : tours, apres, sessions, semestre, etapes, annees.

    `tours` : nombre par clé d'étape. `apres` : le tour après lequel proposer une étape comptée à part.
    `passages` : le même nombre pour les étapes du tour, envoyé par une page d'avant ce choix.
    """
    acteur.exiger(ECRIRE)
    p = t.programme.c
    commun = c.execute(sa.select(p.sessions).where(p.id == acteur.programme_id)).first()
    if not commun:
        raise Introuvable("Aucun programme n'est rattaché à ce compte.")
    ecarts = {}
    if "sessions" in valeurs:
        sessions = _borner(valeurs["sessions"], SESSIONS_MAX)
        ecarts["sessions"] = None if sessions == commun.sessions else sessions
    if "semestre" in valeurs:
        ecarts["semestre_id"] = _semestre(c, acteur, valeurs["semestre"])
    if ecarts:
        _ecrire(c, acteur, ecarts)
    if "passages" in valeurs:
        items = {e["cle"] for e in programmes.reglages(c, acteur.programme_id)["etapes"] if not e["a_part"]}
        actuels = {cle: n for cle, n in tours_par_etape(c, acteur).items() if cle in items}
        passages = _borner(valeurs["passages"], PASSAGES_MAX)
        if len(set(actuels.values())) > 1:
            raise Conflit("Le nombre de tours se règle maintenant par étape : recharge la page.")
        _regler_etapes(c, acteur, "passages", dict.fromkeys(actuels, passages))
    if "tours" in valeurs:
        _regler_etapes(c, acteur, "passages", valeurs["tours"])
    if "apres" in valeurs:
        _regler_etapes(c, acteur, "apres", valeurs["apres"])
    if "etapes" in valeurs:
        _choisir_etapes(c, acteur, valeurs["etapes"])
    if "annees" in valeurs:
        _choisir_annees(c, acteur, valeurs["annees"])


def _borner(valeur: int | None, maximum: int) -> int:
    if valeur is None or not 1 <= valeur <= maximum:
        raise Invalide(f"Ce nombre doit être compris entre 1 et {maximum}.")
    return valeur


def _semestre(c, acteur: Acteur, ident: str | None) -> str | None:
    s = t.semestre.c
    if ident is not None and not c.scalar(
        sa.select(s.id).where(s.id == ident, s.programme_id == acteur.programme_id, s.archive_le.is_(None))
    ):
        raise Introuvable("Ce semestre n'est pas dans ton programme.")
    return ident


def _ecrire(c, acteur: Acteur, ecarts: dict) -> None:
    r = t.reglage.c
    cle = {"utilisateur_id": acteur.utilisateur_id, "programme_id": acteur.programme_id}
    condition = sa.and_(r.utilisateur_id == acteur.utilisateur_id, r.programme_id == acteur.programme_id)
    if not c.execute(t.reglage.update().where(condition).values(**ecarts)).rowcount:
        c.execute(t.reglage.insert().values(**cle, **ecarts))


def _choisir_etapes(c, acteur: Acteur, cles: list[str] | None) -> None:
    e, m = t.etape.c, t.etape_masquee.c
    toutes = dict(
        c.execute(sa.select(e.cle, e.id).where(e.programme_id == acteur.programme_id, e.type == "item")).all()
    )
    if not cles or not set(cles) <= set(toutes):
        raise Invalide("Garde au moins une étape de ton programme.")
    c.execute(
        t.etape_masquee.delete().where(
            m.utilisateur_id == acteur.utilisateur_id, m.etape_id.in_(toutes.values())
        )
    )
    masquees = [ident for cle, ident in toutes.items() if cle not in cles]
    if masquees:
        c.execute(
            t.etape_masquee.insert(),
            [{"utilisateur_id": acteur.utilisateur_id, "etape_id": x} for x in masquees],
        )


def _regler_etapes(c, acteur: Acteur, quoi: str, nombres: dict[str, int] | None) -> None:
    """`quoi` : « passages » ou « apres ». Une ligne n'existe que si l'un des deux s'écarte du programme."""
    e, g = t.etape.c, t.etape_reglee.c
    communes = {
        x["cle"]: x
        for x in c.execute(
            sa.select(e.cle, e.id, e.passages, e.apres).where(e.programme_id == acteur.programme_id)
        ).mappings()
    }
    if not nombres or any(cle not in communes or communes[cle][quoi] is None for cle in nombres):
        raise Invalide("Cette étape n'est pas dans ton programme, ou ne se règle pas ainsi.")
    _, _, _, reglees = _ecarts(c, acteur)
    for cle, n in nombres.items():
        commune = communes[cle]
        voulu = dict(commune) | reglees.get(cle, {}) | {quoi: _borner(n, PASSAGES_MAX)}
        siennes = sa.and_(g.utilisateur_id == acteur.utilisateur_id, g.etape_id == commune["id"])
        c.execute(t.etape_reglee.delete().where(siennes))
        if (voulu["passages"], voulu["apres"]) != (commune["passages"], commune["apres"]):
            c.execute(
                t.etape_reglee.insert().values(
                    utilisateur_id=acteur.utilisateur_id,
                    etape_id=commune["id"],
                    passages=voulu["passages"],
                    apres=voulu["apres"] if voulu["apres"] != commune["apres"] else None,
                )
            )


def _choisir_annees(c, acteur: Acteur, noms: list[str] | None) -> None:
    possibles = {a["nom"] for a in lire(c, acteur)["annees"]}
    if not noms or not set(noms) <= possibles:
        raise Invalide("Garde au moins une des années proposées.")
    communes = set(programmes.reglages(c, acteur.programme_id)["annees"])
    a = t.annee_choisie.c
    c.execute(
        t.annee_choisie.delete().where(
            a.utilisateur_id == acteur.utilisateur_id, a.programme_id == acteur.programme_id
        )
    )
    ecarts = {x: True for x in set(noms) - communes} | {x: False for x in communes - set(noms)}
    if ecarts:
        c.execute(
            t.annee_choisie.insert(),
            [
                {
                    "utilisateur_id": acteur.utilisateur_id,
                    "programme_id": acteur.programme_id,
                    "nom": nom,
                    "suivie": suivie,
                }
                for nom, suivie in ecarts.items()
            ],
        )
