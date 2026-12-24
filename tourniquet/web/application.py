"""Assemblage de l'application."""

import mimetypes
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.gzip import GZipMiddleware

from tourniquet import __version__, base, sauvegarde
from tourniquet.config import Config, lire_config
from tourniquet.erreurs import Erreur, TropDeTentatives
from tourniquet.web import routes_comptes, routes_planning, routes_profil, routes_programme, routes_suivi
from tourniquet.web.securite import proteger

STATIQUE = Path(__file__).parent.parent / "statique"
# Le type du fichier d'installation manque à certains systèmes.
mimetypes.add_type("application/manifest+json", ".webmanifest")
STATUTS = {
    "invalide": 422,
    "non_connecte": 401,
    "interdit": 403,
    "introuvable": 404,
    "conflit": 409,
    "trop_de_tentatives": 429,
}


def creer_app(config: Config | None = None) -> FastAPI:
    config = config or lire_config()
    moteur = base.creer_moteur(config.url_base)
    if base.version_actuelle(moteur) != base.version_attendue():
        moteur.dispose()
        raise RuntimeError("La base n'est pas à jour. Lancez : tourniquet mettre-a-jour")

    @asynccontextmanager
    async def vie(_):
        copies = sauvegarde.Continue(config)
        copies.demarrer()
        yield
        copies.arreter()
        moteur.dispose()

    app = FastAPI(
        title="Tourniquet", version=__version__, lifespan=vie, docs_url=None, redoc_url=None, openapi_url=None
    )
    app.state.config, app.state.moteur = config, moteur
    app.add_middleware(GZipMiddleware, minimum_size=1000)
    proteger(app, config)

    @app.exception_handler(Erreur)
    def _erreur(_: Request, e: Erreur):
        entetes = {"Retry-After": str(e.attente)} if isinstance(e, TropDeTentatives) else None
        return JSONResponse({"code": e.code, "message": e.message}, STATUTS.get(e.code, 400), entetes)

    @app.exception_handler(RequestValidationError)
    def _mal_formee(_: Request, __: RequestValidationError):
        # Sans le détail : il recopierait le mot de passe envoyé.
        return JSONResponse({"code": "invalide", "message": "Requête mal formée."}, 422)

    for module in (routes_comptes, routes_planning, routes_profil, routes_programme, routes_suivi):
        app.include_router(module.routes, prefix="/api/v1")

    app.mount("/statique", StaticFiles(directory=STATIQUE), name="statique")

    @app.get("/")
    def accueil():
        return FileResponse(STATIQUE / "index.html")

    return app
