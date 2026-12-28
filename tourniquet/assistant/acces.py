"""Accès qu'une personne donne à un assistant : une clé, des droits, une échéance."""

from datetime import timedelta

import sqlalchemy as sa

from tourniquet.acteur import Acteur
from tourniquet.base import schema as t
from tourniquet.comptes import secrets
from tourniquet.erreurs import Invalide, NonConnecte
from tourniquet.programme.sdd import IMPORTER
from tourniquet.suivi.service import TEXTES

DUREE = timedelta(days=365)
ACCES_MAX, NOM_MAX = 10, 60
PREFIXE = "tq_"  # reconnaissable si la clé traîne dans un fichier
# Chaque niveau contient le précédent. Ni réglages, ni compte, ni administration ; les SDD ont leur droit.
_LIRE = {"suivi:lire", "programme:lire"}
DROITS = {
    "lire": frozenset(_LIRE),
    "preparer": frozenset(_LIRE | {"planning:ecrire"}),
    "cocher": frozenset(_LIRE | {"planning:ecrire", "suivi:ecrire"}),
}
RELEVE = timedelta(hours=1)  # la dernière utilisation ne s'écrit pas à chaque demande


def _exiger(acteur: Acteur) -> None:
    acteur.exiger("compte:securite")
    acteur.exiger_admin()  # le temps de l'essayer ; à retirer pour l'ouvrir à tous


def creer(c: sa.Connection, acteur: Acteur, nom: str, droits: str, textes: bool, sdd: bool = False) -> str:
    """Rend la clé. Elle n'est montrée qu'ici : la base n'en garde que l'empreinte."""
    _exiger(acteur)
    nom = " ".join(nom.replace("\x00", "").split())
    if not 1 <= len(nom) <= NOM_MAX:
        raise Invalide(f"Donne un nom de {NOM_MAX} caractères au plus.")
    if droits not in DROITS:
        raise Invalide("Ces droits n'existent pas.")
    if sdd:
        acteur.exiger_admin(IMPORTER)  # tient même quand les accès s'ouvriront à tous
    a = t.acces.c
    if c.scalar(sa.select(sa.func.count()).where(a.utilisateur_id == acteur.utilisateur_id)) >= ACCES_MAX:
        raise Invalide(f"Pas plus de {ACCES_MAX} accès : retires-en un d'abord.")
    cle, maintenant = PREFIXE + secrets.nouveau_jeton(), t.maintenant()
    c.execute(
        t.acces.insert().values(
            utilisateur_id=acteur.utilisateur_id,
            empreinte=secrets.empreinte(cle),
            nom=nom,
            droits=droits,
            textes=textes,
            sdd=sdd,
            cree_le=maintenant,
            expire_le=maintenant + DUREE,
        )
    )
    return cle


def lister(c: sa.Connection, acteur: Acteur) -> list[dict]:
    _exiger(acteur)
    a = t.acces.c
    return [
        dict(r)
        for r in c.execute(
            sa.select(a.id, a.nom, a.droits, a.textes, a.sdd, a.expire_le, a.utilise_le)
            .where(a.utilisateur_id == acteur.utilisateur_id)
            .order_by(a.id)
        ).mappings()
    ]


def retirer(c: sa.Connection, acteur: Acteur, ident: int) -> None:
    """Sans effet s'il l'est déjà."""
    _exiger(acteur)
    a = t.acces.c
    c.execute(t.acces.delete().where(a.id == ident, a.utilisateur_id == acteur.utilisateur_id))


def ouvrir(c: sa.Connection, cle: str) -> tuple[Acteur, int | None]:
    """L'acteur derrière une clé, et l'accès dont la dernière utilisation est à noter."""
    u, a, maintenant = t.utilisateur.c, t.acces.c, t.maintenant()
    r = c.execute(
        sa.select(u.id.label("moi"), u.role, u.programme_id, a.id, a.droits, a.textes, a.sdd, a.utilise_le)
        .join(t.acces, a.utilisateur_id == u.id)
        .where(a.empreinte == secrets.empreinte(cle), a.expire_le > maintenant, u.actif)
    ).first()
    if not r:
        raise NonConnecte("Cette clé n'est plus valable. Crée un nouvel accès depuis le profil.")
    portees = (
        DROITS[r.droits]
        | ({TEXTES} if r.textes else set())
        | ({IMPORTER} if r.sdd and r.role == "admin" else set())
    )
    a_noter = r.utilise_le is None or maintenant - r.utilise_le > RELEVE
    return Acteur(r.moi, r.role, r.programme_id, portees, "assistant"), r.id if a_noter else None


def noter_utilisation(c: sa.Connection, ident: int) -> None:
    c.execute(t.acces.update().where(t.acces.c.id == ident).values(utilise_le=t.maintenant()))
