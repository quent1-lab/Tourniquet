"""Lecture d'un fichier de programme : contrôle et mise en forme, sans toucher à la base."""

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import unquote, urlsplit

from tourniquet.base.schema import CODE_SDD
from tourniquet.erreurs import Invalide
from tourniquet.programme.defauts import TONS, couleur


@dataclass
class Contenu:
    """Valeurs du fichier, par code, dans l'ordre."""

    semestres: dict[str, dict[str, Any]] = field(default_factory=dict)
    modules: dict[str, dict[str, Any]] = field(default_factory=dict)
    lignes: dict[str, dict[str, Any]] = field(default_factory=dict)


def _texte(objet: dict, cle: str, ou: str, maximum: int, requis: bool = False) -> str | None:
    valeur = objet.get(cle)
    if valeur is None or (isinstance(valeur, str) and not valeur.strip()):
        if requis:
            raise Invalide(f"{ou} : « {cle} » manque.")
        return None
    if not isinstance(valeur, str):
        raise Invalide(f"{ou} : « {cle} » doit être un texte.")
    valeur = unicodedata.normalize("NFC", " ".join(valeur.split()))
    if not valeur.isascii() and any("\ud800" <= x <= "\udfff" for x in valeur):
        raise Invalide(f"{ou} : « {cle} » contient un caractère illisible.")
    if len(valeur) > maximum:
        raise Invalide(f"{ou} : « {cle} » dépasse {maximum} caractères.")
    return valeur


def _entier(objet: dict, cle: str, ou: str, defaut: int | None = None) -> int | None:
    valeur = objet.get(cle, defaut)
    if valeur is None:
        return None
    if not isinstance(valeur, int) or isinstance(valeur, bool) or not 0 <= valeur < 100_000:
        raise Invalide(f"{ou} : « {cle} » doit être un nombre entier.")
    return valeur


def _liste(objet: Any, cle: str, ou: str) -> list[dict]:
    valeur = objet.get(cle) if isinstance(objet, dict) else None
    if not isinstance(valeur, list) or not all(isinstance(v, dict) for v in valeur):
        raise Invalide(f"{ou} : la liste « {cle} » manque ou est mal formée.")
    return valeur


def _code(texte: str) -> str:
    sans_accent = unicodedata.normalize("NFKD", texte).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", sans_accent.lower()).strip("-")[:60]


def page_lisa(lien: str | None, ou: str = "Lien") -> str | None:
    """Nom de la fiche seul : l'adresse du site LISA change d'une année à l'autre."""
    if not lien:
        return None
    try:
        morceaux = urlsplit(lien)
    except ValueError:
        raise Invalide(f"{ou} : lien LISA non reconnu ({lien[:80]}).") from None
    if not morceaux.scheme and not morceaux.netloc and "/lisa/" not in lien:
        return unicodedata.normalize("NFC", unquote(lien))
    trouve = re.fullmatch(r"/lisa/(?:\d{4}/)?(.+)", morceaux.path)
    if morceaux.scheme != "https" or not (morceaux.hostname or "").endswith(".uness.fr") or not trouve:
        raise Invalide(f"{ou} : lien LISA non reconnu ({lien[:80]}).")
    return unicodedata.normalize("NFC", unquote(trouve[1]))


def _ajouter(dans: dict, code: str, valeurs: dict, quoi: str) -> None:
    if code in dans:
        raise Invalide(f"{quoi} « {code} » apparaît deux fois.")
    dans[code] = valeurs


def lire_item(i: dict, ou: str) -> dict[str, Any]:
    """Ce qu'un item dit de lui-même, qu'il vienne d'un fichier ou d'une correction."""
    autres = i.get("autres_colleges") or []
    if not isinstance(autres, list):
        raise Invalide(f"{ou} : « autres_colleges » doit être une liste.")
    noms = [_texte({"college": n}, "college", ou, 200) for n in [i.get("college"), *autres]]
    if any(noms[1:]) and not noms[0]:
        raise Invalide(f"{ou} : des collèges secondaires sans collège principal.")
    page = page_lisa(_texte(i, "lien_lisa", ou, 2000), ou)
    if page and len(page) > 500:
        raise Invalide(f"{ou} : nom de fiche LISA trop long.")
    return {
        "numero": _entier(i, "numero", ou),
        "libelle": _texte(i, "libelle", ou, 500, requis=True),
        "page_lisa": page,
        "colleges": list(dict.fromkeys(n for n in noms if n)),
    }


def lire(donnees: Any) -> Contenu:
    contenu = Contenu()
    for rang_s, s in enumerate(_liste(donnees, "semestres", "Fichier"), 1):
        nom_s = _texte(s, "nom", f"Semestre {rang_s}", 200, requis=True)
        code_s = _texte(s, "code", nom_s, 60) or _code(nom_s)
        _ajouter(
            contenu.semestres,
            code_s,
            {"nom": nom_s, "ordre": _entier(s, "ordre", nom_s, rang_s)},
            "Le semestre",
        )
        for m in _liste(s, "modules", nom_s):
            rang_m = len(contenu.modules) + 1
            numero = _entier(m, "numero", f"{nom_s}, module {rang_m}")
            nom_m = _texte(m, "nom", f"{nom_s}, module {rang_m}", 200, requis=True)
            code_m = _texte(m, "code", nom_m, 60) or (f"M{numero:02}" if numero is not None else _code(nom_m))
            teinte, ton = couleur((numero or rang_m) - 1)
            ton = _texte(m, "ton", nom_m, 20) or ton
            teinte = _entier(m, "teinte", nom_m, teinte)
            if ton not in TONS or teinte >= 360:
                raise Invalide(f"{nom_m} : couleur inconnue.")
            _ajouter(
                contenu.modules,
                code_m,
                {
                    "semestre": code_s,
                    "numero": numero,
                    "nom": nom_m,
                    "ordre": _entier(m, "ordre", nom_m, rang_m),
                    "teinte": teinte,
                    "ton": ton,
                },
                "Le module",
            )
            for rang_i, i in enumerate(_liste(m, "items", nom_m), 1):
                ou = f"{nom_m}, item {rang_i}"
                code = _texte(i, "id", ou, 60, requis=True)
                if code.startswith(CODE_SDD):
                    raise Invalide(f"{ou} : un identifiant ne commence pas par « {CODE_SDD} ».")
                _ajouter(
                    contenu.lignes,
                    code,
                    {
                        "module": code_m,
                        "ordre": _entier(i, "ordre", ou, rang_i),
                        "note_import": _texte(i, "note_import", ou, 500),
                    }
                    | lire_item(i, ou),
                    "L'item",
                )
    if not contenu.lignes:
        raise Invalide("Le fichier ne contient aucun item.")
    return contenu
