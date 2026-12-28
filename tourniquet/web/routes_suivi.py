import json
from datetime import date

from fastapi import APIRouter, Response
from pydantic import BaseModel, Field

from tourniquet.base import ecriture, lecture
from tourniquet.suivi import service
from tourniquet.web.contexte import Connecte, Ctx, Ident

routes = APIRouter(prefix="/suivi")


class Tour(BaseModel):
    passage: int = Field(ge=1, le=100)
    date: date | None


class Jour(BaseModel):
    date: date | None


class Niveau(BaseModel):
    niveau: str | None = Field(max_length=30)


class Texte(BaseModel):
    texte: str = Field(max_length=10_000)


class NoteAnnale(BaseModel):
    module: str = Field(max_length=36)
    annee: str = Field(max_length=20)
    session: int = Field(ge=1, le=100)
    note: float = Field(allow_inf_nan=False)


class NoteTour(BaseModel):
    note: float | None = Field(allow_inf_nan=False)


class Cible(BaseModel):
    items: list[str] = Field(max_length=2000)
    etapes: dict[str, int] = Field(max_length=50)
    niveau: str | None = Field(None, max_length=30)


class Lot(BaseModel):
    cibles: list[Cible] = Field(max_length=200)


@routes.get("")
def suivi(acteur: Connecte, ctx: Ctx):
    with lecture(ctx.moteur) as c:
        donnees = service.lire(c, acteur)
    # Écrit directement : des milliers de dates, que la conversion habituelle ralentit.
    return Response(
        json.dumps(donnees, ensure_ascii=False, default=lambda d: d.isoformat()),
        media_type="application/json",
    )


@routes.post("/items/{ligne}/etapes/{etape}", status_code=204)
def valider(ligne: str, etape: str, corps: Tour, acteur: Connecte, ctx: Ctx):
    with ecriture(ctx.moteur) as c:
        service.valider(c, acteur, ligne, etape, corps.passage, corps.date)


@routes.put("/items/{ligne}/etapes/{etape}/{passage}", status_code=204)
def dater(ligne: str, etape: str, passage: Ident, corps: Jour, acteur: Connecte, ctx: Ctx):
    with ecriture(ctx.moteur) as c:
        service.dater(c, acteur, ligne, etape, passage, corps.date)


@routes.put("/items/{ligne}/etapes/{etape}/{passage}/note", status_code=204)
def noter(ligne: str, etape: str, passage: Ident, corps: NoteTour, acteur: Connecte, ctx: Ctx):
    with ecriture(ctx.moteur) as c:
        service.noter(c, acteur, ligne, etape, passage, corps.note)


@routes.delete("/items/{ligne}/etapes/{etape}/{passage}", status_code=204)
def retirer(ligne: str, etape: str, passage: Ident, acteur: Connecte, ctx: Ctx):
    with ecriture(ctx.moteur) as c:
        service.retirer(c, acteur, ligne, etape, passage)


@routes.put("/items/{ligne}/maitrise", status_code=204)
def evaluer(ligne: str, corps: Niveau, acteur: Connecte, ctx: Ctx):
    with ecriture(ctx.moteur) as c:
        service.evaluer(c, acteur, ligne, corps.niveau)


@routes.put("/items/{ligne}/remarque", status_code=204)
def remarquer(ligne: str, corps: Texte, acteur: Connecte, ctx: Ctx):
    with ecriture(ctx.moteur) as c:
        service.remarquer(c, acteur, ligne, corps.texte)


@routes.post("/lots", status_code=201)
def completer(corps: Lot, acteur: Connecte, ctx: Ctx):
    with ecriture(ctx.moteur) as c:
        return {"id": service.completer(c, acteur, corps.model_dump()["cibles"])}


@routes.delete("/lots/{ident}", status_code=204)
def defaire(ident: Ident, acteur: Connecte, ctx: Ctx):
    with ecriture(ctx.moteur) as c:
        service.defaire(c, acteur, ident)


@routes.post("/annales", status_code=201)
def noter_annale(corps: NoteAnnale, acteur: Connecte, ctx: Ctx):
    with ecriture(ctx.moteur) as c:
        return {"id": service.noter_annale(c, acteur, corps.module, corps.annee, corps.session, corps.note)}


@routes.delete("/annales/{ident}", status_code=204)
def retirer_annale(ident: Ident, acteur: Connecte, ctx: Ctx):
    with ecriture(ctx.moteur) as c:
        service.retirer_annale(c, acteur, ident)


@routes.post("/annales/{ident}/retablir", status_code=204)
def retablir_annale(ident: Ident, acteur: Connecte, ctx: Ctx):
    with ecriture(ctx.moteur) as c:
        service.retirer_annale(c, acteur, ident, retiree=False)


@routes.post("/notes", status_code=201)
def ajouter_note(corps: Texte, acteur: Connecte, ctx: Ctx):
    with ecriture(ctx.moteur) as c:
        return {"id": service.ecrire_note(c, acteur, corps.texte)}


@routes.put("/notes/{ident}", status_code=204)
def modifier_note(ident: Ident, corps: Texte, acteur: Connecte, ctx: Ctx):
    with ecriture(ctx.moteur) as c:
        service.ecrire_note(c, acteur, corps.texte, ident)


@routes.delete("/notes/{ident}", status_code=204)
def retirer_note(ident: Ident, acteur: Connecte, ctx: Ctx):
    with ecriture(ctx.moteur) as c:
        service.retirer_note(c, acteur, ident)


@routes.post("/notes/{ident}/retablir", status_code=204)
def retablir_note(ident: Ident, acteur: Connecte, ctx: Ctx):
    with ecriture(ctx.moteur) as c:
        service.retirer_note(c, acteur, ident, retiree=False)
