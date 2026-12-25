"""Utilisateurs, sessions, liens d'accès."""

import re
import unicodedata
from datetime import timedelta
from pathlib import Path

import sqlalchemy as sa

from tourniquet.acteur import Acteur
from tourniquet.base import ecriture, lecture
from tourniquet.base import schema as t
from tourniquet.comptes import secrets
from tourniquet.erreurs import Conflit, Interdit, Introuvable, Invalide, NonConnecte, TropDeTentatives

DUREE_SESSION = timedelta(days=30)
DUREE_INVITATION = timedelta(days=7)
DUREE_MOT_DE_PASSE = timedelta(days=1)

FENETRE = timedelta(minutes=15)
ESSAIS_LIBRES = 5  # par compte et par adresse, avant un délai qui double
ESSAIS_PAR_ADRESSE = 60
ATTENTE_MAX = 900

LIEN_INVALIDE = "Ce lien n'est plus valable. Demande-en un nouveau."


def normaliser_email(email: str) -> str:
    email = unicodedata.normalize("NFKC", email).strip().lower()
    if len(email) > 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise Invalide("Cette adresse électronique n'est pas valide.")
    return email


def _nom(nom: str) -> str:
    nom = " ".join(nom.split())
    if not 1 <= len(nom) <= 100:
        raise Invalide("Le nom doit compter entre 1 et 100 caractères.")
    return nom


def _creer(c, email: str, nom: str, hache: str, role: str, programme_id: str | None) -> str:
    if c.scalar(sa.select(t.utilisateur.c.id).where(t.utilisateur.c.email == email)):
        raise Conflit("Un compte existe déjà avec cette adresse.")
    ident = t.nouvel_id()
    c.execute(
        t.utilisateur.insert().values(
            id=ident,
            email=email,
            nom=_nom(nom),
            mot_de_passe=hache,
            role=role,
            programme_id=programme_id,
            actif=True,
            cree_le=t.maintenant(),
        )
    )
    return ident


def creer_admin(c, acteur: Acteur, email: str, nom: str, mot_de_passe: str, programme_id: str | None) -> str:
    acteur.exiger_admin()
    return _creer(c, normaliser_email(email), nom, secrets.hacher(mot_de_passe), "admin", programme_id)


# --- Connexion ---


def _controler_essais(c, compte: str, adresse: str) -> None:
    """Compte l'essai avant de le vérifier : des essais simultanés ne passent pas à côté."""
    maintenant = t.maintenant()
    ta = t.tentative.c
    c.execute(t.tentative.delete().where(ta.le < maintenant - FENETRE))
    for cle, libres in ((compte, ESSAIS_LIBRES), (adresse, ESSAIS_PAR_ADRESSE)):
        nombre, dernier = c.execute(sa.select(sa.func.count(), sa.func.max(ta.le)).where(ta.cle == cle)).one()
        if nombre >= libres:
            delai = min(30 * 2 ** min(nombre - libres, 10), ATTENTE_MAX)
            reste = (dernier + timedelta(seconds=delai) - maintenant).total_seconds()
            if reste > 0:
                raise TropDeTentatives("Trop d'essais. Réessaie dans quelques minutes.", int(reste) + 1)
    c.execute(t.tentative.insert(), [{"cle": compte, "le": maintenant}, {"cle": adresse, "le": maintenant}])


def _essai(moteur: sa.Engine, sujet: str, ip: str, hache: str | None, mot_de_passe: str) -> bool:
    compte, adresse = secrets.empreinte(f"compte|{sujet}|{ip}"), secrets.empreinte(f"ip|{ip}")
    with ecriture(moteur) as c:
        _controler_essais(c, compte, adresse)
    if not secrets.verifier(hache, mot_de_passe):
        return False
    with ecriture(moteur) as c:
        nombre = c.execute(t.tentative.delete().where(t.tentative.c.cle == compte)).rowcount
        derniers = (
            sa.select(t.tentative.c.id)
            .where(t.tentative.c.cle == adresse)
            .order_by(t.tentative.c.id.desc())
            .limit(nombre)
        )
        c.execute(t.tentative.delete().where(t.tentative.c.id.in_(derniers)))
    return True


def _ouvrir_session(c, utilisateur_id: str) -> str:
    jeton, maintenant = secrets.nouveau_jeton(), t.maintenant()
    c.execute(t.session.delete().where(t.session.c.expire_le < maintenant))
    c.execute(
        t.session.insert().values(
            empreinte=secrets.empreinte(jeton),
            utilisateur_id=utilisateur_id,
            cree_le=maintenant,
            expire_le=maintenant + DUREE_SESSION,
        )
    )
    return jeton


def connecter(moteur: sa.Engine, email: str, mot_de_passe: str, ip: str) -> str:
    """Jeton de session. Le même message couvre compte inconnu, désactivé et mot de passe faux."""
    refus = NonConnecte("Adresse ou mot de passe incorrect.")
    try:
        email = normaliser_email(email)
    except Invalide:
        raise refus from None
    u = t.utilisateur.c
    with lecture(moteur) as c:
        compte = c.execute(sa.select(u.id, u.mot_de_passe).where(u.email == email, u.actif)).first()
    if not _essai(moteur, email, ip, compte and compte.mot_de_passe, mot_de_passe):
        raise refus
    with ecriture(moteur) as c:
        # Le compte a pu changer pendant la vérification.
        actuel = c.scalar(sa.select(u.mot_de_passe).where(u.id == compte.id, u.actif))
        if actuel != compte.mot_de_passe:
            raise refus
        return _ouvrir_session(c, compte.id)


def lire_session(c, jeton: str | None) -> tuple[Acteur, dict]:
    if not jeton:
        raise NonConnecte("Connecte-toi pour continuer.")
    u, s = t.utilisateur.c, t.session.c
    r = c.execute(
        sa.select(u.id, u.email, u.nom, u.role, u.programme_id, u.style, u.depart_le)
        .join(t.session, s.utilisateur_id == u.id)
        .where(s.empreinte == secrets.empreinte(jeton), s.expire_le > t.maintenant(), u.actif)
    ).first()
    if not r:
        raise NonConnecte("Connecte-toi pour continuer.")
    return Acteur(r.id, r.role, r.programme_id), {
        "nom": r.nom,
        "email": r.email,
        "role": r.role,
        "style": r.style,
        "depart": r.depart_le is not None,
    }


def deconnecter(c, jeton: str) -> None:
    c.execute(t.session.delete().where(t.session.c.empreinte == secrets.empreinte(jeton)))


def _remplacer_mot_de_passe(c, utilisateur_id: str, hache: str) -> str:
    """Ferme toutes les sessions, retire les accès et les liens en cours, puis ouvre une session neuve."""
    c.execute(t.utilisateur.update().where(t.utilisateur.c.id == utilisateur_id).values(mot_de_passe=hache))
    c.execute(t.session.delete().where(t.session.c.utilisateur_id == utilisateur_id))
    c.execute(t.acces.delete().where(t.acces.c.utilisateur_id == utilisateur_id))
    c.execute(t.lien_acces.delete().where(t.lien_acces.c.utilisateur_id == utilisateur_id))
    return _ouvrir_session(c, utilisateur_id)


def changer_mot_de_passe(moteur: sa.Engine, acteur: Acteur, actuel: str, nouveau: str, ip: str) -> str:
    acteur.exiger("compte:securite")
    u = t.utilisateur.c
    with lecture(moteur) as c:
        hache = c.scalar(sa.select(u.mot_de_passe).where(u.id == acteur.utilisateur_id))
    secrets.controler(nouveau)
    if not _essai(moteur, acteur.utilisateur_id, ip, hache, actuel):
        raise Interdit("Le mot de passe actuel est incorrect.")
    nouveau_hache = secrets.hacher(nouveau)  # coûteux : après le compte des essais
    with ecriture(moteur) as c:
        return _remplacer_mot_de_passe(c, acteur.utilisateur_id, nouveau_hache)


# --- Liens d'accès : invitation ou nouveau mot de passe ---


def _creer_lien(c, duree: timedelta, **valeurs) -> str:
    jeton, maintenant = secrets.nouveau_jeton(), t.maintenant()
    c.execute(
        t.lien_acces.insert().values(
            empreinte=secrets.empreinte(jeton), cree_le=maintenant, expire_le=maintenant + duree, **valeurs
        )
    )
    return jeton


def inviter(c, acteur: Acteur, email: str, programme_id: str | None, role: str = "membre") -> str:
    acteur.exiger_admin()
    email = normaliser_email(email)
    if role not in ("admin", "membre"):
        raise Invalide("Rôle inconnu.")
    if c.scalar(sa.select(t.utilisateur.c.id).where(t.utilisateur.c.email == email)):
        raise Conflit("Un compte existe déjà avec cette adresse.")
    # Une nouvelle invitation remplace la précédente.
    li = t.lien_acces.c
    c.execute(t.lien_acces.delete().where(li.email == email, li.type == "invitation"))
    return _creer_lien(
        c, DUREE_INVITATION, type="invitation", email=email, role=role, programme_id=programme_id
    )


def annuler_invitation(c, acteur: Acteur, email: str) -> None:
    acteur.exiger_admin()
    li = t.lien_acces.c
    c.execute(t.lien_acces.delete().where(li.email == normaliser_email(email), li.type == "invitation"))


def lister(c, acteur: Acteur) -> dict:
    """Les comptes et les invitations en attente. Rien sur l'avancement de chacun."""
    acteur.exiger_admin()
    u, li = t.utilisateur.c, t.lien_acces.c
    comptes = c.execute(sa.select(u.id, u.email, u.nom, u.role, u.cree_le).order_by(u.cree_le, u.id))
    attente = c.execute(
        sa.select(li.email, li.expire_le)
        .where(li.type == "invitation", li.utilise_le.is_(None), li.expire_le > t.maintenant())
        .order_by(li.cree_le.desc())
    )
    return {
        "comptes": [dict(r) for r in comptes.mappings()],
        "invitations": [dict(r) for r in attente.mappings()],
    }


def lien_mot_de_passe(c, acteur: Acteur, email: str) -> str:
    acteur.exiger_admin()
    email = normaliser_email(email)
    ident = c.scalar(sa.select(t.utilisateur.c.id).where(t.utilisateur.c.email == email))
    if not ident:
        raise Introuvable("Aucun compte n'utilise cette adresse.")
    c.execute(t.lien_acces.delete().where(t.lien_acces.c.utilisateur_id == ident))
    return _creer_lien(c, DUREE_MOT_DE_PASSE, type="mot_de_passe", utilisateur_id=ident)


def consulter_lien(c, jeton: str) -> dict:
    """Ce que le lien permet, sans le consommer."""
    li = t.lien_acces.c
    r = c.execute(
        sa.select(li.type, sa.func.coalesce(li.email, t.utilisateur.c.email).label("email"))
        .outerjoin(t.utilisateur, t.utilisateur.c.id == li.utilisateur_id)
        .where(
            li.empreinte == secrets.empreinte(jeton), li.utilise_le.is_(None), li.expire_le > t.maintenant()
        )
    ).first()
    if not r:
        raise Introuvable(LIEN_INVALIDE)
    return {"type": r.type, "email": r.email}


def _consommer(c, jeton: str, type_: str):
    """Une seule requête marque et lit le lien : deux usages simultanés ne passent pas tous les deux."""
    li, maintenant = t.lien_acces.c, t.maintenant()
    r = c.execute(
        t.lien_acces.update()
        .where(
            li.empreinte == secrets.empreinte(jeton),
            li.type == type_,
            li.utilise_le.is_(None),
            li.expire_le > maintenant,
        )
        .values(utilise_le=maintenant)
        .returning(li.email, li.role, li.programme_id, li.utilisateur_id)
    ).first()
    if not r:
        raise Introuvable(LIEN_INVALIDE)
    return r


def accepter_invitation(moteur: sa.Engine, jeton: str, nom: str, mot_de_passe: str) -> str:
    with lecture(moteur) as c:
        consulter_lien(c, jeton)  # avant le hachage, coûteux
    hache = secrets.hacher(mot_de_passe)
    with ecriture(moteur) as c:
        lien = _consommer(c, jeton, "invitation")
        return _ouvrir_session(c, _creer(c, lien.email, nom, hache, lien.role, lien.programme_id))


def reinitialiser(moteur: sa.Engine, jeton: str, mot_de_passe: str) -> str:
    with lecture(moteur) as c:
        consulter_lien(c, jeton)
    hache = secrets.hacher(mot_de_passe)
    with ecriture(moteur) as c:
        lien = _consommer(c, jeton, "mot_de_passe")
        if not c.scalar(sa.select(t.utilisateur.c.actif).where(t.utilisateur.c.id == lien.utilisateur_id)):
            raise Introuvable(LIEN_INVALIDE)
        return _remplacer_mot_de_passe(c, lien.utilisateur_id, hache)


# --- Suppression ---


def supprimer_le_sien(moteur: sa.Engine, acteur: Acteur, mot_de_passe: str, ip: str, registre: Path) -> None:
    acteur.exiger("compte:securite")
    u = t.utilisateur.c
    with lecture(moteur) as c:
        r = c.execute(sa.select(u.email, u.mot_de_passe).where(u.id == acteur.utilisateur_id)).one()
    if not _essai(moteur, acteur.utilisateur_id, ip, r.mot_de_passe, mot_de_passe):
        raise Interdit("Le mot de passe est incorrect.")
    with ecriture(moteur) as c:
        supprimer(c, acteur, r.email, registre)


def supprimer(c, acteur: Acteur, email: str, registre: Path) -> None:
    """Efface le compte et tout ce qui lui appartient.

    L'identifiant, qui ne dit rien de la personne, est noté hors de la base : restaurer une ancienne
    sauvegarde ne ramène pas le compte.
    """
    u = t.utilisateur.c
    email = normaliser_email(email)
    r = c.execute(sa.select(u.id, u.role, u.actif).where(u.email == email)).first()
    if r is None or r.id != acteur.utilisateur_id:
        acteur.exiger_admin()
    else:
        acteur.exiger("compte:securite")
    if r is None:
        raise Introuvable("Aucun compte n'utilise cette adresse.")
    if r.role == "admin":
        autres = sa.select(sa.func.count()).where(u.role == "admin", u.actif, u.id != r.id)
        if not c.scalar(autres):
            raise Conflit("C'est le dernier compte d'administration : il ne peut pas être supprimé.")
    c.execute(t.lien_acces.delete().where(t.lien_acces.c.email == email))
    c.execute(t.utilisateur.delete().where(u.id == r.id))
    registre.parent.mkdir(parents=True, exist_ok=True)
    with registre.open("a") as f:
        f.write(r.id + "\n")
