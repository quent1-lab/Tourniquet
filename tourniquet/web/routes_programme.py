from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field

from tourniquet.base import ecriture, lecture
from tourniquet.profil import service as profil
from tourniquet.programme import corrections, importation, service
from tourniquet.web.contexte import Connecte, Ctx

routes = APIRouter()


class Simulation(BaseModel):
    fichier: dict[str, Any]
    rattachements: dict[str, str] = Field(default_factory=dict)
    ecraser: bool = False


class Application(Simulation):
    empreinte: str = Field(max_length=64)


class Item(BaseModel):
    """Mêmes noms que dans un fichier de programme."""

    module: str = Field(max_length=36)
    numero: int | None = None
    libelle: str = Field(max_length=2000)
    college: str = Field("", max_length=2000)
    autres_colleges: list[str] = Field(default_factory=list, max_length=50)
    lien_lisa: str = Field("", max_length=2000)

    def valeurs(self) -> dict[str, Any]:
        return self.model_dump(exclude={"module"})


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


@routes.get("/admin/items/retires")
def retires(acteur: Connecte, ctx: Ctx):
    with lecture(ctx.moteur) as c:
        return corrections.retires(c, acteur)


@routes.post("/admin/items", status_code=201)
def ajouter(corps: Item, acteur: Connecte, ctx: Ctx):
    with ecriture(ctx.moteur) as c:
        return {"id": corrections.ajouter(c, acteur, corps.module, corps.valeurs())}


@routes.put("/admin/items/{ligne_id}", status_code=204)
def corriger(ligne_id: str, corps: Item, acteur: Connecte, ctx: Ctx):
    with ecriture(ctx.moteur) as c:
        corrections.corriger(c, acteur, ligne_id, corps.module, corps.valeurs())


@routes.delete("/admin/items/{ligne_id}", status_code=204)
def retirer(ligne_id: str, acteur: Connecte, ctx: Ctx):
    with ecriture(ctx.moteur) as c:
        corrections.retirer(c, acteur, ligne_id)


@routes.post("/admin/items/{ligne_id}/retablir", status_code=204)
def remettre(ligne_id: str, acteur: Connecte, ctx: Ctx):
    with ecriture(ctx.moteur) as c:
        corrections.remettre(c, acteur, ligne_id)
