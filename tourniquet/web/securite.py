"""Protections communes à toutes les requêtes."""

from fastapi import Request
from fastapi.responses import JSONResponse

from tourniquet.config import Config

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


def proteger(app, config: Config) -> None:
    @app.middleware("http")
    async def _proteger(requete: Request, suite):
        if requete.method not in SANS_EFFET and not meme_origine(requete, config):
            reponse = JSONResponse({"code": "origine", "message": "Requête refusée."}, 403)
        else:
            reponse = await suite(requete)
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
