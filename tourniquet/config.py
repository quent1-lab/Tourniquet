"""Réglages du serveur, lus dans l'environnement (préfixe TOURNIQUET_)."""

import os
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Config:
    dossier: Path = Path("donnees")
    base: str = ""  # adresse SQLAlchemy ; vide : fichier SQLite dans le dossier
    adresse: str = "http://localhost:8000"  # adresse publique, sans barre finale
    source: str = (
        "https://github.com/quent1-lab/tourniquet"  # code source offert aux utilisateurs (AGPL, art. 13)
    )
    proxys: frozenset[str] = field(default_factory=frozenset)  # seuls hôtes crus sur X-Forwarded-For

    sauvegarde_minutes: int = 15  # copie si la base a changé ; 0 : aucune copie automatique

    @property
    def url_base(self) -> str:
        return self.base or f"sqlite:///{self.dossier / 'tourniquet.db'}"

    def lien(self, jeton: str) -> str:
        """Après le #, le jeton n'est jamais envoyé au serveur avec l'adresse."""
        return f"{self.adresse}/#lien={jeton}"

    @property
    def https(self) -> bool:
        return self.adresse.startswith("https://")

    @property
    def sauvegardes(self) -> Path:
        return self.dossier / "sauvegardes"

    @property
    def supprimes(self) -> Path:
        """Identifiants des comptes supprimés, hors de la base pour survivre à une restauration."""
        return self.dossier / "comptes-supprimes.txt"

    @property
    def copie_externe(self) -> Path:
        """Date de la dernière sauvegarde rangée sur une autre machine."""
        return self.dossier / "copie-externe.txt"

    @property
    def envoi(self) -> Path:
        """Dernier envoi chiffré hors du serveur : réussite, échec, fin du lien."""
        return self.dossier / "envoi.json"

    @property
    def echec_maj(self) -> Path:
        """Dernière mise à jour automatique en échec, s'il y en a une."""
        return self.dossier / "echec-mise-a-jour.json"


def lire_config() -> Config:
    e = os.environ
    defaut = Config()
    return Config(
        dossier=Path(e.get("TOURNIQUET_DOSSIER", defaut.dossier)),
        base=e.get("TOURNIQUET_BASE", ""),
        adresse=e.get("TOURNIQUET_ADRESSE", defaut.adresse).rstrip("/"),
        source=e.get("TOURNIQUET_SOURCE", defaut.source),
        sauvegarde_minutes=int(e.get("TOURNIQUET_SAUVEGARDE_MINUTES", defaut.sauvegarde_minutes)),
        proxys=frozenset(p.strip() for p in e.get("TOURNIQUET_PROXYS", "").split(",") if p.strip()),
    )
