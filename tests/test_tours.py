"""Les tours bouclés se calculent à l'écran et pour l'assistant : une seule table de cas."""

import json
from datetime import date
from pathlib import Path

import pytest

from tourniquet.assistant.outils import Vue

CAS = json.loads(Path(__file__).with_name("tours.json").read_text())


@pytest.mark.parametrize("cas", CAS, ids=lambda cas: cas["nom"])
def test_tours_par_etape(cas):
    vue = Vue.__new__(Vue)
    vue.prevus = dict(zip(("fiche", "qcm", "dp"), cas["prevus"], strict=True))
    vue.etapes = list(vue.prevus)
    vue.du_tour = ["fiche", "qcm"]
    vue.reglages = {"passages": max(cas["prevus"][:2])}
    faits = [[jour and date.fromisoformat(jour) for jour in jours] for jours in cas["faits"]]
    vue.suivi = {"etapes": {"item": dict(zip(vue.etapes, faits, strict=True))}}
    assert vue.tours("item") == cas["tours"]
    fins = [vue.fin_du_tour("item", n + 1) for n in range(cas["tours"])]
    assert fins == [jour and date.fromisoformat(jour) for jour in cas["fins"]]
