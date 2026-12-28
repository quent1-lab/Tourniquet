"""Qui agit. Les services reçoivent un acteur et ignorent comment il s'est identifié.

Une session du site donne toutes les portées. La clé d'un assistant donne un acteur du même utilisateur
avec des portées réduites, sans rien changer aux services.
"""

from dataclasses import dataclass

from tourniquet.erreurs import Interdit

TOUT = frozenset({"*"})


@dataclass(frozen=True)
class Acteur:
    utilisateur_id: str | None
    role: str
    programme_id: str | None = None
    portees: frozenset[str] = TOUT
    origine: str = "site"

    @classmethod
    def systeme(cls) -> "Acteur":
        """La personne qui administre le serveur en ligne de commande."""
        return cls(None, "admin", origine="systeme")

    def peut(self, portee: str) -> bool:
        return "*" in self.portees or portee in self.portees

    def exiger(self, portee: str) -> None:
        if not self.peut(portee):
            raise Interdit("Cet accès ne permet pas cette action.")

    def exiger_admin(self, portee: str = "administration") -> None:
        self.exiger(portee)
        if self.role != "admin":
            raise Interdit("Réservé à l'administration.")
