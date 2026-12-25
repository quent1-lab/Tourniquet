"""Protections communes à toutes les requêtes."""

import logging

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from tourniquet.config import Config

journal = logging.getLogger(__name__)
CSP = "; ".join(
    [
        "default-src 'self'",
        "img-src 'self' data:",
        "object-src 'none'",
        "base-uri 'none'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ]
)
SANS_EFFET = {"GET", "HEAD", "OPTIONS"}
ENTREE_ASSISTANT = "/mcp"
# Un corps JSON prend en mémoire jusqu'à trente fois sa taille : au-delà de ces bornes, il n'est pas lu.
CORPS_MAX = 256 * 1024
FICHIERS, FICHIER_MAX = "/api/v1/admin/programmes/", 2 * 1024 * 1024  # lus une fois l'identité contrôlée


def adresse_ip(requete: Request, config: Config) -> str:
    """Adresse du client. L'en-tête du proxy ne compte que s'il vient d'un proxy déclaré."""
    directe = requete.client.host if requete.client else "inconnue"
    if directe in config.proxys:
        # Le dernier maillon est celui qu'a écrit notre proxy ; les précédents viennent du client.
        transmise = requete.headers.get("x-forwarded-for", "").split(",")[-1].strip()
        return transmise or directe
    return directe


def meme_origine(requete: Request, config: Config) -> bool:
    origine = requete.headers.get("origin")
    if origine is not None:
        return origine == config.adresse
    if requete.url.path == ENTREE_ASSISTANT:
        return True  # hors d'un navigateur ; la clé, jamais envoyée toute seule, fait foi
    return requete.headers.get("sec-fetch-site") == "same-origin"


class CorpsBorne:
    """Refuse un corps trop long, d'après sa longueur annoncée, sinon d'après ce qui arrive."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["path"] == ENTREE_ASSISTANT:  # l'assistant a sa propre borne
            return await self.app(scope, receive, send)
        maximum = FICHIER_MAX if scope["path"].startswith(FICHIERS) else CORPS_MAX
        annoncee = dict(scope["headers"]).get(b"content-length", b"")
        if annoncee.isdigit() and int(annoncee) > maximum:
            return await trop_long()(scope, receive, send)
        recu = 0

        async def recevoir():
            nonlocal recu
            message = await receive()
            recu += len(message.get("body", b""))
            if recu > maximum:
                raise HTTPException(413)
            return message

        await self.app(scope, recevoir, send)


def trop_long() -> JSONResponse:
    return JSONResponse({"code": "trop_long", "message": "Cet envoi est trop volumineux."}, 413)


def proteger(app, config: Config) -> None:
    app.add_middleware(CorpsBorne)

    @app.middleware("http")
    async def _proteger(requete: Request, suite):
        if requete.method not in SANS_EFFET and not meme_origine(requete, config):
            reponse = JSONResponse({"code": "origine", "message": "Requête refusée."}, 403)
        else:
            try:
                reponse = await suite(requete)
            except Exception:
                journal.exception("Demande en échec : %s %s", requete.method, requete.url.path)
                message = "Le serveur a rencontré une erreur."
                reponse = JSONResponse({"code": "panne", "message": message}, 500)
        entetes = reponse.headers
        entetes["Content-Security-Policy"] = CSP
        entetes["X-Content-Type-Options"] = "nosniff"
        entetes["Referrer-Policy"] = "same-origin"
        if config.https:
            entetes["Strict-Transport-Security"] = "max-age=31536000"
        if requete.url.path.startswith("/api/") or requete.url.path == ENTREE_ASSISTANT:
            entetes["Cache-Control"] = "no-store"
        else:
            entetes.setdefault("Cache-Control", "no-cache")
        return reponse
