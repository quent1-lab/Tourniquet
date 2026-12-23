"""Mots de passe et jetons."""

import hashlib
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from tourniquet.erreurs import Invalide

_hacheur = PasswordHasher()
# Vérifié quand le compte n'existe pas : la durée de la réponse ne le révèle pas.
_LEURRE = _hacheur.hash(secrets.token_urlsafe(16))
LONGUEUR_MIN, LONGUEUR_MAX = 10, 200


def hacher(mot_de_passe: str) -> str:
    if len(mot_de_passe) < LONGUEUR_MIN:
        raise Invalide(f"Le mot de passe doit compter au moins {LONGUEUR_MIN} caractères.")
    if len(mot_de_passe) > LONGUEUR_MAX:
        raise Invalide(f"Le mot de passe ne peut pas dépasser {LONGUEUR_MAX} caractères.")
    return _hacheur.hash(mot_de_passe)


def verifier(hache: str | None, mot_de_passe: str) -> bool:
    try:
        return _hacheur.verify(hache or _LEURRE, mot_de_passe[: LONGUEUR_MAX + 1]) and hache is not None
    except (VerificationError, InvalidHashError):
        return False


def nouveau_jeton() -> str:
    return secrets.token_urlsafe(32)


def empreinte(texte: str) -> str:
    """Seule l'empreinte d'un jeton va en base : la lire ne permet pas de se connecter."""
    return hashlib.sha256(texte.encode()).hexdigest()
