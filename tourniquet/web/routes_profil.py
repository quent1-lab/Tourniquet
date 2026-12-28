from fastapi import APIRouter, Response
from pydantic import BaseModel, Field

from tourniquet.base import ecriture, lecture
from tourniquet.comptes import service as comptes
from tourniquet.profil import export, service
from tourniquet.suivi import service as suivi
from tourniquet.web.contexte import Connecte, Ctx

routes = APIRouter(prefix="/profil")
EXCEL = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class Style(BaseModel):
    style: str = Field(max_length=20)


class Reglages(BaseModel):
    """Seuls les champs envoyés changent."""

    passages: int | None = None  # le même pour toutes les étapes : pages ouvertes avant les tours par étape
    tours: dict[str, int] | None = Field(None, max_length=50)
    apres: dict[str, int] | None = Field(None, max_length=50)
    sessions: int | None = None
    semestre: str | None = Field(None, max_length=36)
    etapes: list[str] | None = Field(None, max_length=50)
    annees: list[str] | None = Field(None, max_length=50)


class Suppression(BaseModel):
    mot_de_passe: str = Field(max_length=300)


@routes.get("")
def profil(acteur: Connecte, ctx: Ctx):
    with lecture(ctx.moteur) as c:
        return service.lire(c, acteur) | {"lot": suivi.dernier_lot(c, acteur)}


@routes.put("/style", status_code=204)
def style(corps: Style, acteur: Connecte, ctx: Ctx):
    with ecriture(ctx.moteur) as c:
        service.choisir_style(c, acteur, corps.style)


@routes.put("/reglages", status_code=204)
def reglages(corps: Reglages, acteur: Connecte, ctx: Ctx):
    with ecriture(ctx.moteur) as c:
        service.regler(c, acteur, **corps.model_dump(exclude_unset=True))


@routes.post("/depart", status_code=204)
def commencer(acteur: Connecte, ctx: Ctx):
    with ecriture(ctx.moteur) as c:
        service.commencer(c, acteur)


@routes.get("/export")
def exporter(acteur: Connecte, ctx: Ctx):
    with lecture(ctx.moteur) as c:
        fichier = export.classeur(c, acteur)
    return Response(
        fichier, media_type=EXCEL, headers={"Content-Disposition": 'attachment; filename="tourniquet.xlsx"'}
    )


@routes.post("/suppression", status_code=204)
def supprimer(corps: Suppression, acteur: Connecte, ctx: Ctx, reponse: Response):
    comptes.supprimer_le_sien(ctx.moteur, acteur, corps.mot_de_passe, ctx.ip, ctx.config.supprimes)
    ctx.oublier_session(reponse)
