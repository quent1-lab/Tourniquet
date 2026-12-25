import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from conftest import MDP
from fastapi.testclient import TestClient

from tourniquet.comptes import secrets
from tourniquet.web import creer_app
from tourniquet.web.securite import CORPS_MAX

ORIGINE = {"Origin": "http://testserver"}


@pytest.fixture
def client(moteur, config, admin):
    with TestClient(creer_app(config), headers=ORIGINE) as c:
        yield c


def connecter(client):
    r = client.post("/api/v1/connexion", json={"email": "admin@exemple.fr", "mot_de_passe": MDP})
    assert r.status_code == 204


def par_morceaux(taille):
    """Un corps sans longueur annoncée ; compte ce qui en est réellement lu."""
    lus = []

    def morceaux():
        for _ in range(taille // 10_000):
            lus.append(10_000)
            yield b" " * 10_000

    return morceaux(), lus


@pytest.mark.parametrize("chemin", ["/api/v1/connexion", "/api/v1/liens/consulter", "/api/v1/suivi/lots"])
def test_un_corps_trop_long_est_refuse_sans_etre_garde(client, chemin):
    r = client.post(chemin, content=b" " * (CORPS_MAX + 1), headers={"Content-Type": "application/json"})
    assert r.status_code == 413
    assert r.json()["code"] == "trop_long"
    assert "Content-Security-Policy" in r.headers

    # Longueur non annoncée : c'est ce qui arrive vraiment qui compte.
    corps, _ = par_morceaux(CORPS_MAX * 2)
    r = client.post(chemin, content=corps, headers={"Content-Type": "application/json"})
    assert r.status_code == 413


def test_le_fichier_du_programme_ne_se_lit_qu_apres_l_identite(client, programme, fichier):
    gros = {"fichier": fichier | {"remplissage": "x" * CORPS_MAX}}
    for suite in ("simulation", "import"):
        chemin = f"/api/v1/admin/programmes/{programme}/{suite}"
        # Même mal formé : sans session, le contenu n'est pas regardé.
        assert client.post(chemin, content=b"{").status_code == 401
        assert client.post(chemin, json=gros).status_code == 401
    connecter(client)
    chemin = f"/api/v1/admin/programmes/{programme}/simulation"
    r = client.post(chemin, json=gros)
    assert r.status_code == 200
    assert r.json()["vide"]
    assert client.post(chemin, content=b"{").status_code == 422
    assert client.post(chemin, json={"fichier": []}).status_code == 422
    assert client.post(chemin, content=json.dumps(gros)[:-1] + " " * 3_000_000 + "}").status_code == 413


def test_un_essai_refuse_ne_coute_aucun_hachage(client, monkeypatch):
    connecter(client)
    calculs = []
    vrai = secrets._hacheur.hash
    monkeypatch.setattr(secrets, "_hacheur", SimpleNamespace(hash=lambda m: calculs.append(m) or vrai(m)))
    monkeypatch.setattr(secrets, "verifier", lambda *_: False)
    codes = [
        client.post("/api/v1/compte/mot-de-passe", json={"actuel": "faux", "nouveau": "un autre mot"})
        for _ in range(7)
    ]
    assert [r.status_code for r in codes] == [403] * 5 + [429] * 2
    assert calculs == []


@pytest.mark.parametrize("ident", ["9" * 30, "-1", str(2**63)])
def test_un_identifiant_impossible_n_est_pas_une_panne(client, ident):
    connecter(client)
    client = TestClient(client.app, headers=ORIGINE, cookies=client.cookies, raise_server_exceptions=False)
    for chemin in ("suivi/notes", "suivi/annales", "suivi/lots", "planning/seances", "acces"):
        assert client.delete(f"/api/v1/{chemin}/{ident}").status_code < 500
    r = client.put(f"/api/v1/suivi/notes/{ident}", json={"texte": "x"})
    assert r.status_code < 500


def test_le_script_des_fichiers_gardes_n_est_calcule_qu_une_fois(client, monkeypatch):
    lectures = []
    vrai = Path.read_bytes
    monkeypatch.setattr(Path, "read_bytes", lambda f: lectures.append(f) or vrai(f))
    premier = client.get("/sw.js").text
    deja = len(lectures)
    assert client.get("/sw.js").text == premier
    assert len(lectures) == deja
