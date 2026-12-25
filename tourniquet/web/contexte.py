"""Ce dont une route a besoin : la base, la configuration, l'acteur."""

from typing import Annotated
from urllib.parse import unquote

import sqlalchemy as sa
from fastapi import Depends, Path, Request, Response

from tourniquet.acteur import Acteur
from tourniquet.base import lecture
from tourniquet.base.schema import ENTIER_MAX
from tourniquet.comptes import service as comptes
from tourniquet.config import Config
from tourniquet.erreurs import AutreCompte
from tourniquet.web.securite import adresse_ip


class Contexte:
    def __init__(self, requete: Request):
        self.requete = requete
        self.moteur: sa.Engine = requete.app.state.moteur
        self.config: Config = requete.app.state.config

    @property
    def ip(self) -> str:
        return adresse_ip(self.requete, self.config)

    @property
    def _cookie(self) -> str:
        return "__Host-session" if self.config.https else "session"

    @property
    def jeton(self) -> str | None:
        return self.requete.cookies.get(self._cookie)

    def garder_session(self, reponse: Response, jeton: str) -> None:
        reponse.set_cookie(
            self._cookie,
            jeton,
            max_age=int(comptes.DUREE_SESSION.total_seconds()),
            httponly=True,
            secure=self.config.https,
            samesite="lax",
            path="/",
        )

    def oublier_session(self, reponse: Response) -> None:
        reponse.delete_cookie(self._cookie, path="/", secure=self.config.https, httponly=True, samesite="lax")


Ctx = Annotated[Contexte, Depends(Contexte)]
Ident = Annotated[int, Path(ge=1, le=ENTIER_MAX)]


def _acteur(ctx: Ctx) -> Acteur:
    # Seul endroit où une requête devient un acteur ; un accès par jeton s'ajouterait ici.
    with lecture(ctx.moteur) as c:
        acteur, compte = comptes.lire_session(c, ctx.jeton)
    # Un onglet resté ouvert sur un autre compte dit pour qui il parle : son geste ne change pas de personne.
    attendu = ctx.requete.headers.get("x-compte")
    if attendu is not None and unquote(attendu) != compte["email"]:
        raise AutreCompte("Un autre compte est ouvert dans ce navigateur.")
    return acteur


Connecte = Annotated[Acteur, Depends(_acteur)]
