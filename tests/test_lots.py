from datetime import date

import pytest
import sqlalchemy as sa
from conftest import MDP, SYSTEME
from fastapi.testclient import TestClient

from tourniquet import base
from tourniquet.acteur import Acteur
from tourniquet.base import schema as t
from tourniquet.comptes import service as comptes
from tourniquet.erreurs import Interdit, Introuvable, Invalide
from tourniquet.profil import service as profil
from tourniquet.suivi import service
from tourniquet.web import creer_app

JOUR = date(2026, 1, 5)
TOUT = {"fiche": 3, "qcm": 3, "dp": 3}


@pytest.fixture
def ids(moteur, programme):
    with base.lecture(moteur) as c:
        return dict(c.execute(sa.select(t.ligne.c.code_import, t.ligne.c.id)).all())


@pytest.fixture
def moi(admin, programme):
    return Acteur(admin, "admin", programme)


@pytest.fixture
def faire(moteur):
    def _faire(fonction, *arguments, **options):
        with base.ecriture(moteur) as c:
            return fonction(c, *arguments, **options)

    return _faire


def test_complete_sans_rien_retirer_ni_dater(faire, moi, ids):
    a, b = ids["M01-901-1"], ids["M01-902-1"]
    faire(service.valider, moi, a, "fiche", 1, JOUR)
    for p in (1, 2, 3, 4):
        faire(service.valider, moi, b, "fiche", p, JOUR)
    faire(service.completer, moi, [{"items": [a, b], "etapes": TOUT | {"dp": 1}}])
    lu = faire(service.lire, moi)
    assert lu["etapes"][a] == {"fiche": [JOUR, None, None], "qcm": [None] * 3, "dp": [None]}
    assert lu["etapes"][b]["fiche"] == [JOUR] * 4
    assert lu["niveaux"] == {}
    faire(service.completer, moi, [{"items": [a], "etapes": {"dp": 2}}])
    assert faire(service.lire, moi)["dernier"] == b  # le dernier item travaillé, pas celui du lot


def test_defaire_rend_l_etat_d_avant(faire, moi, ids, moteur):
    a, b = ids["M01-901-1"], ids["M01-902-1"]
    faire(service.valider, moi, a, "fiche", 1, JOUR)
    faire(service.evaluer, moi, a, "moyen")
    avant = faire(service.lire, moi)
    lot = faire(service.completer, moi, [{"items": [a, b], "etapes": TOUT, "niveau": "acquis"}])
    assert faire(service.lire, moi)["niveaux"] == {a: "acquis", b: "acquis"}
    faire(service.defaire, moi, lot)
    assert faire(service.lire, moi) == avant
    faire(service.defaire, moi, lot)  # une seconde fois : sans effet
    assert faire(service.lire, moi) == avant and faire(service.dernier_lot, moi) is None


def test_defaire_garde_ce_qui_a_suivi(faire, moi, ids):
    a = ids["M01-901-1"]
    lot = faire(service.completer, moi, [{"items": [a], "etapes": {"fiche": 2}, "niveau": "moyen"}])
    faire(service.valider, moi, a, "fiche", 3, JOUR)
    faire(service.evaluer, moi, a, "acquis")
    faire(service.defaire, moi, lot)
    lu = faire(service.lire, moi)
    assert lu["etapes"] == {a: {"fiche": [JOUR]}} and lu["niveaux"] == {a: "acquis"}
    faire(service.valider, moi, a, "fiche", 2, JOUR)  # le tour gardé est devenu le premier
    assert faire(service.lire, moi)["etapes"][a]["fiche"] == [JOUR] * 2


def test_dernier_lot(faire, moi, ids):
    a, b, c = ids["M01-901-1"], ids["M01-902-1"], ids["M03-904-1"]
    premier = faire(service.completer, moi, [{"items": [a, c], "etapes": TOUT, "niveau": "acquis"}])
    second = faire(service.completer, moi, [{"items": [a, b], "etapes": TOUT}])
    vu = faire(service.dernier_lot, moi)
    assert (vu["id"], vu["items"], vu["modules"]) == (second, 1, 1)  # a était déjà à trois tours
    faire(service.defaire, moi, second)
    vu = faire(service.dernier_lot, moi)
    assert (vu["id"], vu["items"], vu["modules"]) == (premier, 2, 2)
    assert faire(service.completer, moi, [{"items": [a], "etapes": TOUT}]) is None  # rien à ajouter


def test_lots_refuses(faire, moi, ids, moteur):
    a = ids["M01-901-1"]
    for cible, erreur in (
        ({"items": ["inconnu"], "etapes": TOUT}, Introuvable),
        ({"items": [a], "etapes": {"inconnue": 1}}, Introuvable),
        ({"items": [a], "etapes": {"fiche": 5}}, Invalide),
        ({"items": [a], "etapes": {"fiche": -1}}, Invalide),
        ({"items": [a], "etapes": {}, "niveau": "inconnu"}, Introuvable),
    ):
        with pytest.raises(erreur):
            faire(service.completer, moi, [{"items": [a], "etapes": {"qcm": 1}}, cible])
    assert faire(service.lire, moi)["etapes"] == {}  # tout ou rien
    lecteur = Acteur(moi.utilisateur_id, "admin", moi.programme_id, frozenset({service.LIRE}), "jeton")
    for action in ((service.completer, []), (service.defaire, 1), (profil.commencer,)):
        with pytest.raises(Interdit):
            faire(action[0], lecteur, *action[1:])


def test_depart_et_lots_par_l_api(moteur, config, admin, programme, ids, faire):
    faire(comptes.creer_admin, SYSTEME, "b@exemple.fr", "B", MDP, programme)
    app = creer_app(config)
    origine = {"Origin": "http://testserver"}
    with TestClient(app, headers=origine) as a, TestClient(app, headers=origine) as b:
        for client, email in ((a, "admin@exemple.fr"), (b, "b@exemple.fr")):
            client.post("/api/v1/connexion", json={"email": email, "mot_de_passe": MDP})
        assert a.get("/api/v1/etat").json()["compte"]["depart"] is False
        assert a.post("/api/v1/profil/depart").status_code == 204
        assert a.get("/api/v1/etat").json()["compte"]["depart"] is True
        assert b.get("/api/v1/etat").json()["compte"]["depart"] is False
        corps = {"cibles": [{"items": list(ids.values()), "etapes": TOUT, "niveau": "acquis"}]}
        r = a.post("/api/v1/suivi/lots", json=corps)
        assert r.status_code == 201
        avant = a.get("/api/v1/suivi").json()
        assert len(avant["etapes"]) == len(ids)
        assert b.get("/api/v1/profil").json()["lot"] is None
        assert b.delete(f"/api/v1/suivi/lots/{r.json()['id']}").status_code == 204  # sans effet chez A
        assert a.get("/api/v1/suivi").json() == avant
        assert a.get("/api/v1/profil").json()["lot"]["items"] == len(ids)
        assert a.delete(f"/api/v1/suivi/lots/{r.json()['id']}").status_code == 204
        assert a.get("/api/v1/suivi").json()["etapes"] == {}
