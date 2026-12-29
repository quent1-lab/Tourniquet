import tarfile
import threading
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from conftest import AUTRE_BASE, MDP, SYSTEME
from fastapi.testclient import TestClient

from tourniquet import base, cli, envoi, sauvegarde
from tourniquet.comptes import service as comptes
from tourniquet.config import Config
from tourniquet.web import creer_app

pytestmark = pytest.mark.skipif(bool(AUTRE_BASE), reason="sauvegarde propre à SQLite")
SECRET = "jeton-tres-secret"
API = "/api/v1/admin/envoi"


@pytest.fixture
def depot(monkeypatch):
    """Un stockage qui accepte le bon lien seulement."""
    recus = {}

    class Reponse(BaseHTTPRequestHandler):
        def do_PUT(self):
            corps = self.rfile.read(int(self.headers["Content-Length"]))
            bon = self.path.startswith(f"/{SECRET}/o/")
            if bon:
                recus[self.path.rsplit("/", 1)[1]] = corps
            if self.path.startswith("/ailleurs"):
                self.send_response(307)
                self.send_header("Location", f"/{SECRET}/o/detour")
            else:
                self.send_response(200 if bon else 404)
            self.end_headers()

        def log_message(self, *_):
            pass

    s = HTTPServer(("127.0.0.1", 0), Reponse)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    racine = f"http://127.0.0.1:{s.server_port}"
    monkeypatch.setenv("SAUVEGARDE_URL", f"{racine}/{SECRET}/o/")
    monkeypatch.setenv("SAUVEGARDE_EXPIRE", "2027-09-01T16:30:00+00:00")
    yield racine, recus
    s.shutdown()
    s.server_close()


@pytest.fixture
def cles(tmp_path, monkeypatch):
    """Un faux age, qui marque l'archive : le vrai n'est pas installé partout."""
    outils = tmp_path / "outils"
    outils.mkdir()
    (outils / "age").write_text(
        '#!/bin/sh\n[ "$1$3" = "-R-o" ] && grep -q ^age1 "$2" || exit 1\n{ echo chiffre; cat "$5"; } > "$4"\n'
    )
    (outils / "age").chmod(0o700)
    monkeypatch.setenv("PATH", f"{outils}:/usr/bin:/bin")
    fichier = tmp_path / "cles.txt"
    fichier.write_text("age1essai\n")
    return fichier


@pytest.fixture
def lancer(config, cles, monkeypatch):
    monkeypatch.setattr(cli, "lire_config", lambda: config)
    return lambda: cli.principal(["envoyer-sauvegarde", str(cles)])


def test_envoi_puis_restauration(moteur, config, admin, programme, depot, lancer, tmp_path, capsys):
    with base.ecriture(moteur) as c:
        jeton = comptes.inviter(c, SYSTEME, "sacha@exemple.fr", programme)
    comptes.accepter_invitation(moteur, jeton, "Sacha", MDP)
    with base.ecriture(moteur) as c:
        comptes.supprimer(c, SYSTEME, "sacha@exemple.fr", config.supprimes)
    (config.dossier / ".envoi-reste").mkdir()  # un passage tué en route
    assert lancer() == 0
    ((nom, corps),) = depot[1].items()
    datetime.strptime(nom, "tourniquet_%Y%m%d_%H%M%S.tar.age")
    sortie = capsys.readouterr()
    assert f"{nom} ({len(corps)} octets)" in sortie.out and SECRET not in sortie.out + sortie.err
    assert not list(config.dossier.glob(".envoi-*"))
    assert SECRET not in config.envoi.read_text()
    assert sauvegarde.derniere_copie(config) is None  # l'autre copie garde sa propre alerte

    clair = tmp_path / "archive.tar"
    clair.write_bytes(corps.removeprefix(b"chiffre\n"))
    neuf = Config(dossier=tmp_path / "neuf")
    with tarfile.open(clair) as archive:
        assert archive.getnames() == ["tourniquet.db", "comptes-supprimes.txt"]
        archive.extractall(tmp_path / "reprise", filter="data")
    sauvegarde.restaurer(neuf, tmp_path / "reprise/tourniquet.db")
    m = base.creer_moteur(neuf.url_base)
    assert comptes.connecter(m, "admin@exemple.fr", MDP, "ip")
    m.dispose()


def test_echecs_notes_sans_le_lien(moteur, config, admin, depot, lancer, cles, monkeypatch, capsys):
    racine, recus = depot
    assert lancer() == 0
    reussie = envoi.etat(config)["reussie"]
    recus.clear()
    cas = [
        (f"{racine}/faux-{SECRET}/o/", "HTTP 404"),
        (f"{racine}/ailleurs-{SECRET}/", "HTTP 307"),
        (f"http://127.0.0.1:1/{SECRET}/", "ne répond pas"),
        (f"http://exemple.fr/{SECRET}/", "sans HTTPS"),
        (f"http://127.0.0.1:1/ {SECRET}/", "inattendue"),
        ("", "absent"),
    ]
    for lien, attendu in cas:
        monkeypatch.setenv("SAUVEGARDE_URL", lien)
        assert lancer() == 1
        sortie = capsys.readouterr()
        assert attendu in sortie.err and SECRET not in sortie.out + sortie.err + config.envoi.read_text()
        vu = envoi.etat(config)
        assert attendu in vu["echec"]["raison"] and vu["reussie"] == reussie
        assert not list(config.dossier.glob(".envoi-*"))
    monkeypatch.setenv("SAUVEGARDE_URL", f"{racine}/{SECRET}/o/")
    cles.write_text("n'importe quoi")
    assert lancer() == 1 and "chiffrement" in envoi.etat(config)["echec"]["raison"]
    monkeypatch.setenv("PATH", "/nulle-part")
    assert lancer() == 1 and "age" in envoi.etat(config)["echec"]["raison"]
    assert not recus


def test_etat_montre_a_l_administration(moteur, config, admin, programme, depot, lancer):
    with TestClient(creer_app(config), headers={"Origin": "http://testserver"}) as chef:
        assert chef.get(API).status_code == 401
        chef.post("/api/v1/connexion", json={"email": "admin@exemple.fr", "mot_de_passe": MDP})
        assert chef.get(API).json() == {"envoi": None}
        assert lancer() == 0
        vu = chef.get(API).json()["envoi"]
        assert vu["echec"] is None and vu["expire"].startswith("2027-09-01T16:30")
        assert datetime.now(UTC) - datetime.fromisoformat(vu["reussie"]) < timedelta(minutes=1)
        config.envoi.write_text("abîmé")
        assert chef.get(API).json()["envoi"] == {"reussie": None, "echec": None, "expire": None}
        with base.ecriture(moteur) as c:
            jeton = comptes.inviter(c, SYSTEME, "sacha@exemple.fr", programme)
        session = comptes.accepter_invitation(moteur, jeton, "Sacha", MDP)
        chef.cookies.clear()
        assert chef.get(API, headers={"Cookie": f"session={session}"}).status_code == 403
