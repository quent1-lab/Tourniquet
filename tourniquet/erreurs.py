"""Erreurs du métier. Chaque adaptateur (web, ligne de commande) les traduit à sa façon."""


class Erreur(Exception):
    code = "erreur"

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class Invalide(Erreur):
    code = "invalide"


class NonConnecte(Erreur):
    code = "non_connecte"


class AutreCompte(Erreur):
    code = "autre_compte"


class Interdit(Erreur):
    code = "interdit"


class Introuvable(Erreur):
    code = "introuvable"


class Conflit(Erreur):
    code = "conflit"


class TropDeTentatives(Erreur):
    code = "trop_de_tentatives"

    def __init__(self, message: str, attente: int):
        super().__init__(message)
        self.attente = attente
