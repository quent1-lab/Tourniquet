import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
import sqlalchemy as sa
from conftest import MDP
from fastapi.testclient import TestClient

from tourniquet import base
from tourniquet.acteur import Acteur
from tourniquet.base import schema as t
from tourniquet.comptes import secrets
from tourniquet.erreurs import Invalide
from tourniquet.planning import service as planning
from tourniquet.suivi import service as suivi
from tourniquet.web import creer_app, securite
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


def test_ce_qu_une_personne_peut_accumuler_est_borne(moteur, admin, programme, monkeypatch):
    """La base est copiée tous les quarts d'heure : sans borne, un seul compte remplirait le disque."""
    moi = Acteur(admin, "membre", programme)
    with base.lecture(moteur) as c:
        item, module = c.execute(sa.select(t.ligne.c.id, t.ligne.c.module_id)).first()
        rythme = c.scalar(sa.select(t.rythme.c.cle))
        annee = c.scalar(sa.select(t.annee.c.nom))
    jour = t.maintenant().date()
    ajouts = {
        "bloc_note": lambda c: suivi.ecrire_note(c, moi, "x"),
        "note_annale": lambda c: suivi.noter_annale(c, moi, module, annee, 1, 10),
        "partiel": lambda c: planning.noter_partiel(c, moi, "x", jour, {module: 1}),
        "periode": lambda c: planning.noter_periode(c, moi, "stage", jour, jour, rythme),
        "seance": lambda c: planning.noter_seance(c, moi, "x", jour, [item]),
        "jour_ecos": lambda c: planning.noter_ecos(c, moi, jour),
    }
    assert set(ajouts) == set(suivi.PLAFONDS)
    for nom, ajouter in ajouts.items():
        monkeypatch.setitem(suivi.PLAFONDS, nom, 3)
        with base.ecriture(moteur) as c:
            idents = [ajouter(c) for _ in range(3)]
            suivi.marquer(
                c, moi, getattr(t, nom), idents[0], True, portee="*"
            )  # retirer ne libère pas la place
        with pytest.raises(Invalide), base.ecriture(moteur) as c:
            ajouter(c)


def test_l_historique_de_maitrise_garde_les_dernieres_evaluations(moteur, admin, programme, monkeypatch):
    moi = Acteur(admin, "membre", programme)
    monkeypatch.setattr(suivi, "HISTORIQUE", 4, raising=False)
    m = t.maitrise.c
    with base.ecriture(moteur) as c:
        items = list(c.scalars(sa.select(t.ligne.c.id).limit(2)))
        niveaux = list(c.execute(sa.select(t.niveau.c.cle, t.niveau.c.id).order_by(t.niveau.c.ordre)))[:2]
        suivi.evaluer(c, moi, items[1], niveaux[0].cle)
        for n in range(5):
            suivi.evaluer(c, moi, items[0], niveaux[n % 2].cle)
        for n in range(5, 9):
            suivi.completer(c, moi, [{"items": [items[0]], "etapes": {}, "niveau": niveaux[n % 2].cle}])
        restes = c.execute(sa.select(m.ligne_id, m.niveau_id).order_by(m.id)).all()
    assert [r.niveau_id for r in restes if r.ligne_id == items[0]] == [niveaux[n % 2].id for n in range(5, 9)]
    assert sum(r.ligne_id == items[1] for r in restes) == 1


def test_le_bloc_notes_est_borne_en_volume(moteur, admin, programme, monkeypatch):
    """Tout le bloc-notes part en une réponse : c'est son volume qui pèse sur la mémoire, pas le nombre."""
    moi = Acteur(admin, "membre", programme)
    monkeypatch.setattr(suivi, "TEXTES_MAX", 100, raising=False)
    with base.ecriture(moteur) as c:
        ident = suivi.ecrire_note(c, moi, "x" * 60)
        autre = suivi.ecrire_note(c, moi, "y" * 40)
        suivi.ecrire_note(c, moi, "z" * 60, ident)  # la note remplacée ne compte pas deux fois
        for remplace in (None, autre):
            with pytest.raises(Invalide):
                suivi.ecrire_note(c, moi, "x" * 41, remplace)
        # Les remarques comptent avec les notes : elles se lisent ensemble.
        items = list(c.scalars(sa.select(t.ligne.c.id).limit(2)))
        suivi.retirer_note(c, moi, autre)
        c.execute(t.bloc_note.delete().where(t.bloc_note.c.id == autre))
        suivi.remarquer(c, moi, items[0], "r" * 30)
        suivi.remarquer(c, moi, items[0], "r" * 40)  # remplacée, comptée une fois
        with pytest.raises(Invalide):
            suivi.remarquer(c, moi, items[1], "r")
        suivi.remarquer(c, moi, items[0], "")


def test_une_erreur_de_base_ne_recopie_pas_les_textes(moteur, programme):
    fantome = Acteur("inconnu", "membre", programme)
    with pytest.raises(sa.exc.IntegrityError) as e, base.ecriture(moteur) as c:
        suivi.ecrire_note(c, fantome, "confidence")
    assert "confidence" not in str(e.value)


def test_un_geste_d_un_autre_compte_est_refuse(client):
    """Deux onglets, deux personnes : ce que l'ancien onglet envoie ne va pas dans le compte ouvert depuis."""
    connecter(client)
    note = {"texte": "à moi"}
    for compte, statut in (("alice%40exemple.fr", 409), ("admin%40exemple.fr", 201)):
        r = client.post("/api/v1/suivi/notes", json=note, headers={"X-Compte": compte})
        assert r.status_code == statut
    assert client.post("/api/v1/suivi/notes", json=note).status_code == 201  # interface d'avant
    assert (
        client.get("/api/v1/suivi", headers={"X-Compte": "alice%40exemple.fr"}).json()["code"]
        == "autre_compte"
    )


def test_une_panne_garde_les_protections_et_ne_dit_rien(moteur, config, admin, monkeypatch):
    app = creer_app(config)

    @app.get("/api/v1/panne")
    def panne():
        raise ValueError("détail interne")

    with TestClient(app, raise_server_exceptions=False) as c:
        r = c.get("/api/v1/panne")
    assert r.status_code == 500
    assert "Content-Security-Policy" in r.headers
    assert r.headers["Cache-Control"] == "no-store"
    assert r.json()["code"] == "panne"
    assert "interne" not in r.text


def test_le_suivi_s_envoie_sans_grossir_les_textes(client):
    connecter(client)
    texte = "\U0001f600" * 1000
    client.post("/api/v1/suivi/notes", json={"texte": texte})
    r = client.get("/api/v1/suivi", headers={"Accept-Encoding": "identity"})
    assert r.json()["notes"][0]["texte"] == texte
    assert len(r.content) < 5000  # quatre octets par émoji, et non douze


def test_un_lot_vide_ne_reste_pas(moteur, admin, programme, monkeypatch):
    moi = Acteur(admin, "membre", programme)
    monkeypatch.setattr(suivi, "HISTORIQUE", 2)
    with base.ecriture(moteur) as c:
        item = c.scalar(sa.select(t.ligne.c.id))
        niveaux = list(c.scalars(sa.select(t.niveau.c.cle).order_by(t.niveau.c.ordre)))[:2]
        lots = [
            suivi.completer(c, moi, [{"items": [item], "etapes": {}, "niveau": niveaux[n % 2]}])
            for n in range(6)
        ]
        assert list(c.scalars(sa.select(t.lot.c.id).order_by(t.lot.c.id))) == lots[-2:]


@pytest.mark.parametrize("chemin", ["/api/v1/connexion", "/api/v1/admin/programmes/x/import"])
def test_un_envoi_abandonne_ou_trop_lent(moteur, config, admin, monkeypatch, caplog, chemin):
    with TestClient(creer_app(config), headers=ORIGINE) as c:
        connecter(c)
        cookie = f"session={c.cookies['session']}".encode()
    monkeypatch.setattr(securite, "RECEPTION_MAX", 0.05)
    scope = {"type": "http", "method": "POST", "path": chemin, "raw_path": chemin.encode()}
    scope |= {"query_string": b"", "client": ("test", 1), "scheme": "http", "server": ("test", 80)}
    entetes = [(b"origin", b"http://testserver"), (b"content-type", b"application/json"), (b"cookie", cookie)]
    scope |= {"headers": entetes, "root_path": "", "http_version": "1.1"}

    def envoi(suite):
        messages, envoyes = [{"type": "http.request", "body": b"{", "more_body": True}, suite], []

        async def recevoir():
            message = messages.pop(0) if messages else None
            if message is None:
                await asyncio.sleep(1)
            return message or {"type": "http.disconnect"}

        async def envoyer(message):
            envoyes.append(message)

        asyncio.run(creer_app(config)(dict(scope), recevoir, envoyer))
        return envoyes

    assert envoi(None)[0]["status"] == 408
    envoi({"type": "http.disconnect"})
    assert not [r for r in caplog.records if r.exc_info]
