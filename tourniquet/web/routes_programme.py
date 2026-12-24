from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field

from tourniquet.base import ecriture, lecture
from tourniquet.profil import service as profil
from tourniquet.programme import importation, service
from tourniquet.web.contexte import Connecte, Ctx

routes = APIRouter()


class Simulation(BaseModel):
    fichier: dict[str, Any]
    rattachements: dict[str, str] = Field(default_factory=dict)
    ecraser: bool = False


class Application(Simulation):
    empreinte: str = Field(max_length=64)


@routes.get("/programme")
def programme(acteur: Connecte, ctx: Ctx):
    with lecture(ctx.moteur) as c:
        return service.lire(c, acteur) | {"reglages": profil.reglages(c, acteur)}


@routes.get("/admin/programmes")
def programmes(acteur: Connecte, ctx: Ctx):
    with lecture(ctx.moteur) as c:
        return service.lister(c, acteur)


@routes.post("/admin/programmes/{programme_id}/simulation")
def simulation(programme_id: str, corps: Simulation, acteur: Connecte, ctx: Ctx):
    with lecture(ctx.moteur) as c:
        return importation.simuler(
            c, acteur, programme_id, corps.fichier, corps.rattachements, corps.ecraser
        ).dict()


@routes.post("/admin/programmes/{programme_id}/import")
def application(programme_id: str, corps: Application, acteur: Connecte, ctx: Ctx):
    with ecriture(ctx.moteur) as c:
        return importation.appliquer(
            c, acteur, programme_id, corps.fichier, corps.empreinte, corps.rattachements, corps.ecraser
        ).dict()
