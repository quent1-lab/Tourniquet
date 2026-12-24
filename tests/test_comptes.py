import json
import re
import shutil
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
import sqlalchemy as sa
from conftest import MDP, SYSTEME
from fastapi.testclient import TestClient

from tourniquet import base
from tourniquet.base import schema as t
from tourniquet.comptes import secrets, service
from tourniquet.config import Config
from tourniquet.erreurs import Conflit, Introuvable, NonConnecte, TropDeTentatives
from tourniquet.web import application, creer_app

ORIGINE = {"Origin": "http://testserver"}


@pytest.fixture
def client(moteur, config, admin):
    with TestClient(creer_app(config), headers=ORIGINE) as c:
        yield c


def connexion(client, mdp=MDP, email="admin@exemple.fr"):
    return client.post("/api/v1/connexion", json={"email": email, "mot_de_passe": mdp})


def inviter(moteur, programme, email="membre@exemple.fr"):
    with base.ecriture(moteur) as c:
        return service.inviter(c, SYSTEME, email, programme)


def test_connexion_et_deconnexion(client):
    assert client.get("/api/v1/programme").status_code == 401
    r = connexion(client, email=" Admin@Exemple.FR ")
    assert r.status_code == 204
    assert "HttpOnly" in r.headers["set-cookie"] and "samesite=lax" in r.headers["set-cookie"].lower()
    assert client.get("/api/v1/etat").json()["compte"]["nom"] == "Admin"
    jeton = client.cookies["session"]
    assert client.post("/api/v1/deconnexion").status_code == 204
    client.cookies.set("session", jeton)
    assert client.get("/api/v1/programme").status_code == 401  # fermée côté serveur aussi


def test_origine_etrangere_refusee(client):
    for entetes in ({"Origin": "https://ailleurs.fr"}, {"Origin": "null"}):
        r = client.post(
            "/api/v1/connexion", json={"email": "admin@exemple.fr", "mot_de_passe": MDP}, headers=entetes
        )
        assert r.status_code == 403
    del client.headers["Origin"]
    assert connexion(client).status_code == 403


def test_meme_reponse_compte_inconnu_ou_mot_de_passe_faux(client):
    a, b = connexion(client, "mauvais mot de passe"), connexion(client, MDP, "inconnu@exemple.fr")
    assert a.status_code == b.status_code == 401 and a.json() == b.json()


def test_trop_d_essais(moteur, admin):
    for _ in range(service.ESSAIS_LIBRES):
        with pytest.raises(NonConnecte):
            service.connecter(moteur, "admin@exemple.fr", "faux", "1.1.1.1")
    with pytest.raises(TropDeTentatives) as e:
        service.connecter(moteur, "admin@exemple.fr", MDP, "1.1.1.1")
    assert 0 < e.value.attente <= 31
    assert service.connecter(moteur, "admin@exemple.fr", MDP, "2.2.2.2")  # le titulaire n'est pas bloqué


def test_essais_simultanes_comptes(moteur, admin):
    def essayer(_):
        try:
            service.connecter(moteur, "admin@exemple.fr", "faux", "1.1.1.1")
        except (NonConnecte, TropDeTentatives) as e:
            return type(e)

    with ThreadPoolExecutor(8) as p:
        resultats = list(p.map(essayer, range(16)))
    assert resultats.count(NonConnecte) == service.ESSAIS_LIBRES


def test_ip_du_proxy_declare_seulement(moteur, config, admin):
    from starlette.requests import Request

    from tourniquet.web.securite import adresse_ip

    def requete(directe):
        return Request(
            {
                "type": "http",
                "client": (directe, 1),
                "headers": [(b"x-forwarded-for", b"6.6.6.6, 9.9.9.9")],
            }
        )

    c = Config(proxys=frozenset({"127.0.0.1"}))
    assert adresse_ip(requete("127.0.0.1"), c) == "9.9.9.9"
    assert adresse_ip(requete("5.5.5.5"), c) == "5.5.5.5"


def test_invitation_a_usage_unique(client, moteur, programme):
    jeton = inviter(moteur, programme)
    assert client.post("/api/v1/liens/consulter", json={"jeton": jeton}).json()["type"] == "invitation"
    corps = {"jeton": jeton, "nom": "Membre", "mot_de_passe": MDP}
    assert client.post("/api/v1/liens/mot-de-passe", json=corps).status_code == 404  # mauvais usage du lien
    assert client.post("/api/v1/liens/invitation", json=corps | {"mot_de_passe": "court"}).status_code == 422
    assert client.post("/api/v1/liens/invitation", json=corps).status_code == 204
    assert client.get("/api/v1/etat").json()["compte"]["role"] == "membre"
    assert client.post("/api/v1/liens/invitation", json=corps).status_code == 404
    assert client.get("/api/v1/programme").status_code == 200
    assert client.get("/api/v1/admin/programmes").status_code == 403


def test_invitation_simultanee(moteur, programme):
    jeton = inviter(moteur, programme)

    def accepter(n):
        try:
            return bool(service.accepter_invitation(moteur, jeton, f"N{n}", MDP))
        except (Introuvable, Conflit):
            return False

    with ThreadPoolExecutor(4) as p:
        assert sum(p.map(accepter, range(4))) == 1


def test_lien_expire(moteur, programme):
    jeton = inviter(moteur, programme)
    with base.ecriture(moteur) as c:
        c.execute(t.lien_acces.update().values(expire_le=t.maintenant() - timedelta(seconds=1)))
    with pytest.raises(Introuvable):
        service.accepter_invitation(moteur, jeton, "N", MDP)


def test_reinitialisation_ferme_toutes_les_sessions(moteur, admin):
    vieille = service.connecter(moteur, "admin@exemple.fr", MDP, "ip")
    with base.ecriture(moteur) as c:
        jeton = service.lien_mot_de_passe(c, SYSTEME, "admin@exemple.fr")
    neuve = service.reinitialiser(moteur, jeton, "un autre mot de passe")
    with base.lecture(moteur) as c:
        with pytest.raises(NonConnecte):
            service.lire_session(c, vieille)
        assert service.lire_session(c, neuve)[0].utilisateur_id == admin
    with pytest.raises(NonConnecte):
        service.connecter(moteur, "admin@exemple.fr", MDP, "ip")


def test_changer_son_mot_de_passe(client):
    connexion(client)
    ancien = client.cookies["session"]
    corps = {"actuel": "faux", "nouveau": "un autre mot de passe"}
    assert client.post("/api/v1/compte/mot-de-passe", json=corps).status_code == 403
    assert client.post("/api/v1/compte/mot-de-passe", json=corps | {"actuel": MDP}).status_code == 204
    assert client.cookies["session"] != ancien
    assert client.get("/api/v1/programme").status_code == 200


def test_compte_desactive_perd_l_acces(client, moteur):
    connexion(client)
    with base.ecriture(moteur) as c:
        c.execute(t.utilisateur.update().values(actif=False))
    assert client.get("/api/v1/programme").status_code == 401
    assert connexion(client).status_code == 401


def test_dernier_admin_protege(moteur, config, admin):
    with pytest.raises(Conflit), base.ecriture(moteur) as c:
        service.supprimer(c, SYSTEME, "admin@exemple.fr", config.supprimes)


def test_aucun_secret_en_clair(moteur, programme, admin):
    lien = inviter(moteur, programme)
    session = service.connecter(moteur, "admin@exemple.fr", MDP, "ip")
    with base.lecture(moteur) as c:
        tout = repr([c.execute(sa.select(table)).all() for table in t.metadata.tables.values()])
    assert not any(secret in tout for secret in (lien, session, MDP))


def test_import_par_l_api(client, programme, fichier):
    connexion(client)
    fichier["semestres"][0]["modules"][0]["items"].pop()
    url = f"/api/v1/admin/programmes/{programme}"
    r = client.post(f"{url}/simulation", json={"fichier": fichier}).json()
    assert len(r["archivages"]) == 1
    corps = {"fichier": fichier, "empreinte": r["empreinte"]}
    assert client.post(f"{url}/import", json=corps).status_code == 200
    assert client.post(f"{url}/import", json=corps).status_code == 409


def test_entetes_et_erreur_sans_fuite(client):
    r = client.post("/api/v1/connexion", json={"mot_de_passe": "tres secret"})
    assert r.status_code == 422 and "secret" not in r.text
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]


def test_le_site_s_installe(client):
    """Ce que demandent les navigateurs : un manifeste lisible et des icônes à la taille annoncée."""
    page = client.get("/").text
    r = client.get("/statique/application.webmanifest")
    assert r.headers["content-type"].startswith("application/manifest+json")
    m = r.json()
    assert m["display"] == "standalone" and client.get(m["start_url"]).status_code == 200
    assert {"192x192", "512x512"} <= {i["sizes"] for i in m["icons"]}
    icones = {i["src"]: i["sizes"] for i in m["icons"]} | {"/statique/icones/souris-pomme-180.png": "180x180"}
    for adresse, taille in icones.items():
        png = client.get(adresse).content
        assert "x".join(str(int.from_bytes(png[k : k + 4])) for k in (16, 20)) == taille
    assert 'rel="manifest"' in page and 'rel="apple-touch-icon"' in page


def test_fichiers_gardes_sur_l_appareil(client, monkeypatch, tmp_path):
    """Tous les fichiers de la page y sont, rien des données ; un fichier modifié change la version."""
    r = client.get("/sw.js")
    assert (
        r.headers["content-type"].startswith("text/javascript") and r.headers["cache-control"] == "no-cache"
    )
    tete = r.text.splitlines()[0]
    adresses = json.loads(tete[tete.index("[") : -1])
    assert all(client.get(a).status_code == 200 for a in adresses)
    assert set(re.findall(r'(?:src|href)="(/[^"]*)"', client.get("/").text)) <= set(adresses)
    assert not [a for a in adresses if a.startswith("/api")]
    copie = tmp_path / "statique"
    shutil.copytree(application.STATIQUE, copie)
    monkeypatch.setattr(application, "STATIQUE", copie)
    assert client.get("/sw.js").text == r.text
    (copie / "js/dom.js").write_text("// autre")
    assert client.get("/sw.js").text.splitlines()[0] != tete


def test_cookie_https(moteur, config, tmp_path, admin):
    c = Config(dossier=tmp_path, base=config.base, adresse="https://testserver")
    with TestClient(creer_app(c), base_url="https://testserver", headers={"Origin": c.adresse}) as client:
        entete = connexion(client).headers["set-cookie"]
        assert entete.startswith("__Host-session=") and "Secure" in entete


def test_les_calculs_de_mot_de_passe_sont_limites(monkeypatch):
    """Chacun prend 64 Mo : sans limite, une vague de connexions épuise la mémoire du serveur."""
    verrou, en_cours, pic = threading.Lock(), 0, 0

    class Temoin:
        def _calculer(self, *_):
            nonlocal en_cours, pic
            with verrou:
                en_cours += 1
                pic = max(pic, en_cours)
            time.sleep(0.02)
            with verrou:
                en_cours -= 1
            return True

        hash = verify = _calculer

    monkeypatch.setattr(secrets, "_hacheur", Temoin())
    with ThreadPoolExecutor(12) as fils:
        faits = [fils.submit(secrets.verifier, "x", MDP) for _ in range(12)]
        faits += [fils.submit(secrets.hacher, MDP) for _ in range(12)]
        assert all(f.result() for f in faits)
    assert pic == secrets.CALCULS_SIMULTANES
