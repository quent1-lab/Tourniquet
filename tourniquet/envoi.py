"""Sauvegarde chiffrée, envoyée hors du serveur par un lien d'envoi en écriture seule.

Le lien est un secret : il vient de l'environnement et n'apparaît ni dans un message, ni dans le journal,
ni dans la liste des processus.
"""

import json
import os
import shutil
import subprocess
import tarfile
import tempfile
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

from tourniquet import sauvegarde
from tourniquet.config import Config
from tourniquet.erreurs import Erreur, Invalide

DELAI = 60  # secondes sans réponse avant d'abandonner
PROVISOIRE = ".envoi-"


class _SansDetour(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_):
        return None  # l'archive ne part que là où on l'a demandé


_ouvreur = urllib.request.build_opener(urllib.request.ProxyHandler({}), _SansDetour)


def envoyer(config: Config, cles: Path) -> tuple[str, int]:
    """Copie, chiffre et envoie la base. Rend le nom et la taille de l'archive."""
    try:
        nom, taille = _passer(config, cles, os.environ.get("SAUVEGARDE_URL", "").strip())
    except Exception as e:
        # Une erreur de bibliothèque peut citer le lien : on n'en garde que le nom.
        raison = e.message if isinstance(e, Erreur) else f"Erreur inattendue ({type(e).__name__})."
        _noter(config, raison)
        raise Invalide(raison) from None
    _noter(config, None)
    return nom, taille


def _passer(config: Config, cles: Path, lien: str) -> tuple[str, int]:
    adresse = urlsplit(lien)
    if adresse.scheme != "https" and (adresse.scheme, adresse.hostname) != ("http", "127.0.0.1"):
        raise Invalide("Lien d'envoi absent ou sans HTTPS (SAUVEGARDE_URL).")
    if not cles.is_file():
        raise Invalide("Fichier de clés publiques introuvable.")
    for reste in config.dossier.glob(f"{PROVISOIRE}*"):  # un passage tué en route
        shutil.rmtree(reste, ignore_errors=True)
    with tempfile.TemporaryDirectory(dir=config.dossier, prefix=PROVISOIRE) as d:
        dossier = Path(d)
        copie, clair, chiffre = dossier / "tourniquet.db", dossier / "clair.tar", dossier / "chiffre.age"
        sauvegarde.copier_vers(config, copie)
        with tarfile.open(clair, "w") as archive:
            archive.add(copie, copie.name)
            # Lue après la base : sans elle, une restauration ramènerait les comptes supprimés.
            if config.supprimes.exists():
                archive.add(config.supprimes, config.supprimes.name)
        try:
            subprocess.run(  # noqa: S603 (aucun argument ne vient du web)
                ["age", "-R", cles, "-o", chiffre, clair],  # noqa: S607
                check=True,
                capture_output=True,
                timeout=120,
            )
        except FileNotFoundError:
            raise Invalide("Le programme age n'est pas installé.") from None
        except subprocess.SubprocessError:
            raise Invalide("Le chiffrement a échoué ; vérifiez le fichier de clés publiques.") from None
        contenu = chiffre.read_bytes()
    nom = f"tourniquet_{datetime.now(UTC):%Y%m%d_%H%M%S}.tar.age"
    _deposer(f"{lien.rstrip('/')}/{nom}", contenu)
    return nom, len(contenu)


def _deposer(url: str, contenu: bytes) -> None:
    # Le schéma est contrôlé par `_passer`.
    demande = urllib.request.Request(url, contenu, {"Content-Type": "application/octet-stream"}, method="PUT")  # noqa: S310
    try:
        with _ouvreur.open(demande, timeout=DELAI):
            pass
    except urllib.error.HTTPError as e:
        e.close()
        raise Invalide(f"Envoi refusé (HTTP {e.code}) ; le lien est peut-être faux ou expiré.") from None
    except OSError:
        raise Invalide("Le serveur de sauvegarde ne répond pas.") from None


def _noter(config: Config, raison: str | None) -> None:
    """Le site lit ce fichier : il n'a jamais besoin du lien."""
    avant = etat(config) or {}
    maintenant = datetime.now(UTC)
    reussie = avant.get("reussie") if raison else maintenant
    fin = _date(os.environ.get("SAUVEGARDE_EXPIRE", "").strip()) or avant.get("expire")
    x = {
        "reussie": reussie and reussie.isoformat(),
        "echec": raison and {"le": maintenant.isoformat(), "raison": raison},
        "expire": fin and fin.isoformat(),
    }
    config.dossier.mkdir(parents=True, exist_ok=True, mode=0o700)
    provisoire = config.envoi.with_suffix(".tmp")
    provisoire.write_text(json.dumps(x))
    provisoire.replace(config.envoi)


def _date(texte: str | None) -> datetime | None:
    try:
        le = datetime.fromisoformat(texte or "")
    except ValueError:
        return None
    return le if le.tzinfo else le.replace(tzinfo=UTC)


def etat(config: Config) -> dict | None:
    """Rien tant qu'aucun envoi n'a été tenté."""
    try:
        x = json.loads(config.envoi.read_text())
        echec = x["echec"] and {"le": _date(x["echec"]["le"]), "raison": str(x["echec"]["raison"])}
        return {"reussie": _date(x["reussie"]), "echec": echec, "expire": _date(x["expire"])}
    except FileNotFoundError:
        return None
    except (ValueError, KeyError, TypeError):
        return {"reussie": None, "echec": None, "expire": None}  # illisible vaut jamais réussi
