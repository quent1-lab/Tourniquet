"""Échec d'une mise à jour automatique, montré à l'administration jusqu'à la prochaine réussie."""

import json
from datetime import UTC, datetime

from tourniquet.config import Config


def noter_echec(config: Config, version: str | None) -> None:
    """Sans version : la dernière mise à jour a réussi, l'alerte disparaît."""
    if not version:
        config.echec_maj.unlink(missing_ok=True)
        return
    config.dossier.mkdir(parents=True, exist_ok=True, mode=0o700)
    provisoire = config.echec_maj.with_suffix(".tmp")
    provisoire.write_text(json.dumps({"version": version[:40], "le": datetime.now(UTC).isoformat()}))
    provisoire.replace(config.echec_maj)


def dernier_echec(config: Config) -> dict | None:
    try:
        x = json.loads(config.echec_maj.read_text())
        return {"version": str(x["version"]), "le": datetime.fromisoformat(x["le"])}
    except FileNotFoundError:
        return None
    except (ValueError, KeyError, TypeError):
        return {"version": None, "le": None}  # illisible : un échec a quand même été noté
