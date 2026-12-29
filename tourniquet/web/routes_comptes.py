from fastapi import APIRouter, Response
from pydantic import BaseModel, Field

from tourniquet import __version__, envoi, miseajour, sauvegarde
from tourniquet.base import ecriture, lecture
from tourniquet.comptes import service
from tourniquet.erreurs import NonConnecte
from tourniquet.web.contexte import Connecte, Ctx

routes = APIRouter()

Texte = Field(max_length=300)


class Connexion(BaseModel):
    email: str = Texte
    mot_de_passe: str = Texte


class Lien(BaseModel):
    jeton: str = Texte


class Adresse(BaseModel):
    email: str = Texte


class Invitation(Lien):
    nom: str = Texte
    mot_de_passe: str = Texte


class NouveauMotDePasse(Lien):
    mot_de_passe: str = Texte


class Changement(BaseModel):
    actuel: str = Texte
    nouveau: str = Texte


@routes.get("/etat")
def etat(ctx: Ctx):
    try:
        with lecture(ctx.moteur) as c:
            compte = service.lire_session(c, ctx.jeton)[1]
    except NonConnecte:
        compte = None
    return {"version": __version__, "source": ctx.config.source, "compte": compte}


@routes.post("/connexion", status_code=204)
def connexion(corps: Connexion, ctx: Ctx, reponse: Response):
    ctx.garder_session(reponse, service.connecter(ctx.moteur, corps.email, corps.mot_de_passe, ctx.ip))


@routes.post("/deconnexion", status_code=204)
def deconnexion(ctx: Ctx, reponse: Response):
    if ctx.jeton:
        with ecriture(ctx.moteur) as c:
            service.deconnecter(c, ctx.jeton)
    ctx.oublier_session(reponse)


@routes.post("/compte/mot-de-passe", status_code=204)
def mot_de_passe(corps: Changement, acteur: Connecte, ctx: Ctx, reponse: Response):
    jeton = service.changer_mot_de_passe(ctx.moteur, acteur, corps.actuel, corps.nouveau, ctx.ip)
    ctx.garder_session(reponse, jeton)


# --- Administration : le lien est rendu une seule fois, la base n'en garde qu'une empreinte ---


@routes.get("/admin/comptes")
def comptes(acteur: Connecte, ctx: Ctx):
    with lecture(ctx.moteur) as c:
        return service.lister(c, acteur)


@routes.get("/admin/copie")
def copie(acteur: Connecte, ctx: Ctx):
    acteur.exiger_admin()
    return {"le": sauvegarde.derniere_copie(ctx.config)}


@routes.get("/admin/envoi")
def dernier_envoi(acteur: Connecte, ctx: Ctx):
    acteur.exiger_admin()
    return {"envoi": envoi.etat(ctx.config)}


@routes.get("/admin/mise-a-jour")
def mise_a_jour(acteur: Connecte, ctx: Ctx):
    acteur.exiger_admin()
    return {"echec": miseajour.dernier_echec(ctx.config)}


@routes.post("/admin/invitations")
def inviter(corps: Adresse, acteur: Connecte, ctx: Ctx):
    with ecriture(ctx.moteur) as c:
        jeton = service.inviter(c, acteur, corps.email, acteur.programme_id)
    return {"lien": ctx.config.lien(jeton)}


@routes.post("/admin/invitations/annulation", status_code=204)
def annuler_invitation(corps: Adresse, acteur: Connecte, ctx: Ctx):
    with ecriture(ctx.moteur) as c:
        service.annuler_invitation(c, acteur, corps.email)


@routes.post("/admin/liens/mot-de-passe")
def lien_mot_de_passe(corps: Adresse, acteur: Connecte, ctx: Ctx):
    with ecriture(ctx.moteur) as c:
        return {"lien": ctx.config.lien(service.lien_mot_de_passe(c, acteur, corps.email))}


# Le jeton arrive dans le corps d'un POST, jamais dans une adresse : ni journal, ni aperçu de messagerie.
@routes.post("/liens/consulter")
def consulter(corps: Lien, ctx: Ctx):
    with lecture(ctx.moteur) as c:
        return service.consulter_lien(c, corps.jeton)


@routes.post("/liens/invitation", status_code=204)
def invitation(corps: Invitation, ctx: Ctx, reponse: Response):
    ctx.garder_session(
        reponse, service.accepter_invitation(ctx.moteur, corps.jeton, corps.nom, corps.mot_de_passe)
    )


@routes.post("/liens/mot-de-passe", status_code=204)
def reinitialisation(corps: NouveauMotDePasse, ctx: Ctx, reponse: Response):
    ctx.garder_session(reponse, service.reinitialiser(ctx.moteur, corps.jeton, corps.mot_de_passe))
