"""Accès d'un assistant : les donner depuis le profil, et le point d'entrée qu'il appelle avec sa clé."""

import asyncio

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from tourniquet.assistant import acces, protocole
from tourniquet.base import ecriture, lecture
from tourniquet.erreurs import NonConnecte
from tourniquet.web.contexte import Connecte, Ctx, Ident
from tourniquet.web.securite import ENTREE_ASSISTANT

routes = APIRouter(prefix="/acces")
CORPS_MAX = 256 * 1024
RECEPTION_MAX = 20  # secondes pour recevoir tout le message


class Acces(BaseModel):
    nom: str = Field(max_length=200)
    droits: str = Field(max_length=20)
    textes: bool = False
    sdd: bool = False


@routes.get("")
def lister(acteur: Connecte, ctx: Ctx):
    with lecture(ctx.moteur) as c:
        return acces.lister(c, acteur)


@routes.post("", status_code=201)
def creer(corps: Acces, acteur: Connecte, ctx: Ctx):
    with ecriture(ctx.moteur) as c:
        cle = acces.creer(c, acteur, corps.nom, corps.droits, corps.textes, corps.sdd)
    return {"cle": cle, "adresse": ctx.config.adresse + ENTREE_ASSISTANT}


@routes.delete("/{ident}", status_code=204)
def retirer(ident: Ident, acteur: Connecte, ctx: Ctx):
    with ecriture(ctx.moteur) as c:
        acces.retirer(c, acteur, ident)


entree = APIRouter()


@entree.post(ENTREE_ASSISTANT)
async def demander(requete: Request, ctx: Ctx):
    # La clé d'abord : sans elle, le corps n'est même pas lu.
    genre, _, cle = requete.headers.get("authorization", "").partition(" ")
    if genre.lower() != "bearer":
        cle = ""
    corps = b""
    try:
        await run_in_threadpool(_ouvrir, ctx.moteur, cle.strip())
        async with asyncio.timeout(RECEPTION_MAX):
            async for morceau in requete.stream():
                corps += morceau
                if len(corps) > CORPS_MAX:
                    return JSONResponse(protocole.erreur(protocole.DEMANDE, "Message trop long."), 413)
        # Encore une fois : la clé a pu être retirée pendant l'envoi.
        acteur = await run_in_threadpool(_ouvrir, ctx.moteur, cle.strip())
    except NonConnecte as e:
        return JSONResponse(
            {"code": e.code, "message": e.message}, 401, {"WWW-Authenticate": 'Bearer realm="tourniquet"'}
        )
    except TimeoutError:
        return JSONResponse(protocole.erreur(protocole.DEMANDE, "Message trop long à venir."), 408)
    statut, reponse = await run_in_threadpool(protocole.repondre, ctx.moteur, acteur, corps, requete.headers)
    return Response(status_code=statut) if reponse is None else JSONResponse(reponse, statut)


def _ouvrir(moteur, cle: str):
    with lecture(moteur) as c:
        acteur, a_noter = acces.ouvrir(c, cle)
    if a_noter:
        with ecriture(moteur) as c:
            acces.noter_utilisation(c, a_noter)
    return acteur
