from datetime import date

from fastapi import APIRouter
from pydantic import BaseModel, Field

from tourniquet.base import ecriture, lecture
from tourniquet.planning import service
from tourniquet.web.contexte import Connecte, Ctx, Ident

routes = APIRouter(prefix="/planning")


class Partiel(BaseModel):
    nom: str = Field(max_length=200)
    jour: date
    debut: date | None = None
    modules: dict[str, int] = Field(max_length=100)


class Periode(BaseModel):
    type: str = Field(max_length=20)
    debut: date
    fin: date
    rythme: str = Field(max_length=30)


class Seance(BaseModel):
    titre: str = Field(max_length=200)
    jour: date
    etapes: list[str] | None = Field(default=None, max_length=20)
    etape: str | None = Field(default=None, max_length=30)  # envoyé par l'interface d'avant `etapes`
    lignes: list[str] = Field(max_length=100)

    def prevues(self) -> list[str]:
        return self.etapes if self.etapes is not None else [self.etape] if self.etape else []


class Ecos(BaseModel):
    jour: date


class Rythmes(BaseModel):
    items: dict[str, int] = Field(max_length=20)


@routes.get("")
def planning(acteur: Connecte, ctx: Ctx):
    with lecture(ctx.moteur) as c:
        return service.lire(c, acteur)


@routes.put("/rythmes", status_code=204)
def rythmes(corps: Rythmes, acteur: Connecte, ctx: Ctx):
    with ecriture(ctx.moteur) as c:
        service.regler_rythmes(c, acteur, corps.items)


@routes.post("/partiels", status_code=201)
def ajouter_partiel(corps: Partiel, acteur: Connecte, ctx: Ctx):
    with ecriture(ctx.moteur) as c:
        return {
            "id": service.noter_partiel(c, acteur, corps.nom, corps.jour, corps.modules, debut=corps.debut)
        }


@routes.put("/partiels/{ident}", status_code=204)
def modifier_partiel(ident: Ident, corps: Partiel, acteur: Connecte, ctx: Ctx):
    with ecriture(ctx.moteur) as c:
        service.noter_partiel(c, acteur, corps.nom, corps.jour, corps.modules, ident, corps.debut)


@routes.delete("/partiels/{ident}", status_code=204)
def retirer_partiel(ident: Ident, acteur: Connecte, ctx: Ctx):
    with ecriture(ctx.moteur) as c:
        service.retirer_partiel(c, acteur, ident)


@routes.post("/partiels/{ident}/retablir", status_code=204)
def retablir_partiel(ident: Ident, acteur: Connecte, ctx: Ctx):
    with ecriture(ctx.moteur) as c:
        service.retirer_partiel(c, acteur, ident, retire=False)


@routes.post("/periodes", status_code=201)
def ajouter_periode(corps: Periode, acteur: Connecte, ctx: Ctx):
    with ecriture(ctx.moteur) as c:
        return {"id": service.noter_periode(c, acteur, corps.type, corps.debut, corps.fin, corps.rythme)}


@routes.put("/periodes/{ident}", status_code=204)
def modifier_periode(ident: Ident, corps: Periode, acteur: Connecte, ctx: Ctx):
    with ecriture(ctx.moteur) as c:
        service.noter_periode(c, acteur, corps.type, corps.debut, corps.fin, corps.rythme, ident)


@routes.delete("/periodes/{ident}", status_code=204)
def retirer_periode(ident: Ident, acteur: Connecte, ctx: Ctx):
    with ecriture(ctx.moteur) as c:
        service.retirer_periode(c, acteur, ident)


@routes.post("/periodes/{ident}/retablir", status_code=204)
def retablir_periode(ident: Ident, acteur: Connecte, ctx: Ctx):
    with ecriture(ctx.moteur) as c:
        service.retirer_periode(c, acteur, ident, retiree=False)


@routes.post("/seances", status_code=201)
def ajouter_seance(corps: Seance, acteur: Connecte, ctx: Ctx):
    with ecriture(ctx.moteur) as c:
        return {"id": service.noter_seance(c, acteur, corps.titre, corps.jour, corps.lignes, corps.prevues())}


@routes.put("/seances/{ident}", status_code=204)
def modifier_seance(ident: Ident, corps: Seance, acteur: Connecte, ctx: Ctx):
    with ecriture(ctx.moteur) as c:
        service.noter_seance(c, acteur, corps.titre, corps.jour, corps.lignes, corps.prevues(), ident)


@routes.delete("/seances/{ident}", status_code=204)
def retirer_seance(ident: Ident, acteur: Connecte, ctx: Ctx):
    with ecriture(ctx.moteur) as c:
        service.retirer_seance(c, acteur, ident)


@routes.post("/seances/{ident}/retablir", status_code=204)
def retablir_seance(ident: Ident, acteur: Connecte, ctx: Ctx):
    with ecriture(ctx.moteur) as c:
        service.retirer_seance(c, acteur, ident, retiree=False)


@routes.post("/ecos", status_code=201)
def ajouter_ecos(corps: Ecos, acteur: Connecte, ctx: Ctx):
    with ecriture(ctx.moteur) as c:
        return {"id": service.noter_ecos(c, acteur, corps.jour)}


@routes.put("/ecos/{ident}", status_code=204)
def modifier_ecos(ident: Ident, corps: Ecos, acteur: Connecte, ctx: Ctx):
    with ecriture(ctx.moteur) as c:
        service.noter_ecos(c, acteur, corps.jour, ident)


@routes.delete("/ecos/{ident}", status_code=204)
def retirer_ecos(ident: Ident, acteur: Connecte, ctx: Ctx):
    with ecriture(ctx.moteur) as c:
        service.retirer_ecos(c, acteur, ident)


@routes.post("/ecos/{ident}/retablir", status_code=204)
def retablir_ecos(ident: Ident, acteur: Connecte, ctx: Ctx):
    with ecriture(ctx.moteur) as c:
        service.retirer_ecos(c, acteur, ident, retire=False)
