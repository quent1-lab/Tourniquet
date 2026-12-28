import asyncio
import json
from datetime import timedelta

import pytest
import sqlalchemy as sa
from conftest import MDP, SYSTEME
from fastapi.testclient import TestClient

from tourniquet import base
from tourniquet.acteur import Acteur
from tourniquet.assistant import acces, protocole
from tourniquet.assistant.outils import OUTILS, Vue
from tourniquet.base import schema as t
from tourniquet.comptes import service as comptes
from tourniquet.erreurs import Interdit, Invalide, NonConnecte
from tourniquet.planning import service as planning
from tourniquet.programme import sdd
from tourniquet.programme import service as programmes
from tourniquet.suivi import service as suivi
from tourniquet.web import creer_app, routes_assistant

SDD = {"verifier_sdd", "importer_sdd"}
META = {
    "io.modelcontextprotocol/protocolVersion": "2026-07-28",
    "io.modelcontextprotocol/clientCapabilities": {},
}


@pytest.fixture
def moi(admin, programme):
    return Acteur(admin, "admin", programme)


@pytest.fixture
def faire(moteur):
    def _faire(fonction, *arguments, **options):
        with base.ecriture(moteur) as c:
            return fonction(c, *arguments, **options)

    return _faire


@pytest.fixture
def client(moteur, config):
    with TestClient(creer_app(config)) as c:
        yield c


@pytest.fixture
def appeler(faire, moi, client):
    """Un outil appelé comme le ferait un assistant. Rend le résultat, ou l'erreur en texte."""
    cles = {}

    def _appeler(outil, droits="cocher", textes=False, sdd=False, **arguments):
        if (droits, textes, sdd) not in cles:
            cles[droits, textes, sdd] = faire(acces.creer, moi, "Essai", droits, textes, sdd)
        corps = {"jsonrpc": "2.0", "id": 1, "method": "tools/call"}
        corps["params"] = {"name": outil, "arguments": arguments}
        r = client.post("/mcp", json=corps, headers=porteur(cles[droits, textes, sdd])).json()
        if "error" in r:
            return r["error"]["message"]
        texte = r["result"]["content"][0]["text"]
        return texte if r["result"]["isError"] else json.loads(texte)

    return _appeler


def porteur(cle):
    return {"Authorization": f"Bearer {cle}"}


def actuel(methode, parametres=None, **changes):
    corps = {"jsonrpc": "2.0", "id": 7, "method": methode, "params": (parametres or {}) | {"_meta": META}}
    entetes = {"MCP-Protocol-Version": "2026-07-28", "Mcp-Method": methode}
    return {"json": corps, "headers": entetes | changes}


# --- La clé ---


def test_cle_gardee_en_empreinte_retiree_expiree(faire, moi):
    cle = faire(acces.creer, moi, " Mon  assistant ", "preparer", False)
    (x,) = faire(acces.lister, moi)
    assert (x["nom"], x["droits"], x["textes"], x["utilise_le"]) == ("Mon assistant", "preparer", False, None)
    assert cle not in repr(faire(lambda c: c.execute(sa.select(t.acces)).all()))
    acteur, a_noter = faire(acces.ouvrir, cle)
    assert (acteur.utilisateur_id, acteur.origine, a_noter) == (moi.utilisateur_id, "assistant", x["id"])
    faire(acces.noter_utilisation, x["id"])
    assert faire(acces.ouvrir, cle)[1] is None  # déjà notée il y a moins d'une heure
    faire(lambda c: c.execute(t.acces.update().values(expire_le=t.maintenant() - timedelta(seconds=1))))
    with pytest.raises(NonConnecte):
        faire(acces.ouvrir, cle)
    faire(acces.retirer, moi, x["id"])
    assert faire(acces.lister, moi) == []


def test_acces_refuses(faire, moi):
    for nom, droits in (("", "lire"), ("x" * 61, "lire"), ("x", "administrer")):
        with pytest.raises(Invalide):
            faire(acces.creer, moi, nom, droits, False)
    for _ in range(acces.ACCES_MAX):
        cle = faire(acces.creer, moi, "x", "cocher", True)
    with pytest.raises(Invalide):
        faire(acces.creer, moi, "x", "lire", False)
    assistant = faire(acces.ouvrir, cle)[0]
    membre = Acteur(moi.utilisateur_id, "membre", moi.programme_id)
    for acteur in (assistant, membre):
        with pytest.raises(Interdit):
            faire(acces.creer, acteur, "x", "lire", False)
        with pytest.raises(Interdit):
            faire(acces.lister, acteur)
    # Ni compte, ni administration, même avec tous les droits et un rôle d'administration.
    with pytest.raises(Interdit):
        faire(comptes.lister, assistant)
    with pytest.raises(Interdit):
        assistant.exiger("compte:securite")


def test_acces_d_un_autre_intouchable(faire, moi, programme):
    faire(acces.creer, moi, "x", "lire", False)
    autre = faire(comptes.creer_admin, SYSTEME, "autre@exemple.fr", "Autre", MDP, programme)
    autre = Acteur(autre, "admin", programme)
    assert faire(acces.lister, autre) == []
    faire(acces.retirer, autre, faire(acces.lister, moi)[0]["id"])
    assert len(faire(acces.lister, moi)) == 1


def test_mot_de_passe_change_retire_les_acces(moteur, faire, moi):
    faire(acces.creer, moi, "x", "lire", False)
    comptes.changer_mot_de_passe(moteur, moi, MDP, "un autre mot de passe", "ip")
    assert faire(acces.lister, moi) == []


# --- Le protocole ---


def test_ancienne_ouverture(client, faire, moi):
    client.headers.update(porteur(faire(acces.creer, moi, "x", "lire", False)))

    def dire(methode, **parametres):
        return client.post(
            "/mcp", json={"jsonrpc": "2.0", "id": "a", "method": methode, "params": parametres}
        ).json()

    r = dire("initialize", protocolVersion="2025-06-18", capabilities={}, clientInfo={"name": "x"})
    assert r["id"] == "a" and r["result"]["protocolVersion"] == "2025-06-18"
    assert r["result"]["serverInfo"]["name"] == "tourniquet"
    assert dire("initialize", protocolVersion="1999")["result"]["protocolVersion"] == "2025-11-25"
    r = client.post("/mcp", json={"jsonrpc": "2.0", "method": "notifications/initialized"})
    assert (r.status_code, r.content) == (202, b"")
    assert dire("ping")["result"] == {}
    assert dire("resources/list")["error"]["code"] == -32601
    assert "resultType" not in dire("tools/list")["result"]
    assert client.get("/mcp").status_code == client.delete("/mcp").status_code == 405


def test_facon_actuelle(client, faire, moi):
    client.headers.update(porteur(faire(acces.creer, moi, "x", "lire", False)))
    r = client.post("/mcp", **actuel("server/discover")).json()["result"]
    assert "2026-07-28" in r["supportedVersions"] and r["resultType"] == "complete"
    assert {"ttlMs", "cacheScope", "capabilities"} <= set(r)
    r = client.post("/mcp", **actuel("tools/list")).json()["result"]
    assert {"resultType", "tools", "ttlMs", "cacheScope"} <= set(r)
    appel = {"name": "avancement", "arguments": {}}
    r = client.post("/mcp", **actuel("tools/call", appel, **{"Mcp-Name": "avancement"})).json()["result"]
    assert r["resultType"] == "complete" and not r["isError"]
    code_de_base64 = {"Mcp-Name": "=?base64?YXZhbmNlbWVudA==?="}
    assert client.post("/mcp", **actuel("tools/call", appel, **code_de_base64)).status_code == 200

    def refus(demande):
        r = client.post("/mcp", **demande)
        return r.status_code, r.json()["error"]["code"]

    assert refus(actuel("tools/call", appel, **{"Mcp-Name": "annales"})) == (400, -32020)
    assert refus(actuel("tools/list", **{"Mcp-Method": "ping"})) == (400, -32020)
    assert refus(actuel("tools/list", **{"MCP-Protocol-Version": "2025-11-25"})) == (400, -32020)
    assert refus(actuel("initialize")) == refus(actuel("ping")) == (404, -32601)
    inconnue = actuel("tools/list", **{"MCP-Protocol-Version": "1900-01-01"})
    inconnue["json"]["params"] = {"_meta": META | {"io.modelcontextprotocol/protocolVersion": "1900-01-01"}}
    assert refus(inconnue) == (400, -32022)
    sans_meta = actuel("tools/list")
    del sans_meta["json"]["params"]
    assert refus(sans_meta) == (400, -32602)


def test_porte_fermee(client, faire, moi, monkeypatch):
    cle = faire(acces.creer, moi, "x", "lire", False)
    demande = {"jsonrpc": "2.0", "id": 1, "method": "ping"}
    for entete in ({}, porteur("tq_faux"), porteur(""), {"Authorization": f"Basic {cle}"}):
        r = client.post("/mcp", json=demande, headers=entete)
        assert r.status_code == 401 and r.headers["www-authenticate"].startswith("Bearer")
    assert client.post(f"/mcp?cle={cle}", json=demande).status_code == 401
    ailleurs = porteur(cle) | {"Origin": "https://ailleurs.example"}
    assert client.post("/mcp", json=demande, headers=ailleurs).status_code == 403
    # La clé n'ouvre pas le site, et le site n'accepte toujours rien sans origine.
    assert client.get("/api/v1/suivi", headers=porteur(cle)).status_code == 401
    assert client.post("/api/v1/deconnexion", headers=porteur(cle)).status_code == 403
    client.headers.update(porteur(cle))
    for corps in (b"{", b"[]", b"[" * 100_000, b'{"jsonrpc":"2.0","id":null,"method":"ping"}'):
        assert client.post("/mcp", content=corps).status_code == 400
    assert client.post("/mcp", content=b" " * 300_000).status_code == 413

    def casser(*_):
        raise RuntimeError("secret")

    monkeypatch.setattr(protocole, "permis", casser)
    r = client.post("/mcp", json=demande | {"method": "tools/list"})
    assert r.status_code == 500 and "secret" not in r.text


def test_outils_selon_les_droits(client, faire, moi, appeler):
    def noms(droits, textes=False, sdd=False):
        cle = faire(acces.creer, moi, "x", droits, textes, sdd)
        r = client.post(
            "/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, headers=porteur(cle)
        )
        return {o["name"]: o for o in r.json()["result"]["tools"]}

    lire, preparer, cocher = noms("lire"), noms("preparer"), noms("cocher")
    assert set(lire) < set(preparer) < set(cocher) == set(OUTILS) - {"bloc_notes", *SDD}
    assert all(o["annotations"]["readOnlyHint"] for o in lire.values())
    assert set(noms("lire", True)) - set(lire) == {"bloc_notes"}
    assert set(noms("lire", sdd=True)) - set(lire) == SDD
    seance = {"titre": "x", "jour": "2026-12-24", "items": ["x"]}
    assert "non permis" in appeler("prevoir_seance", "lire", **seance)
    assert "non permis" in appeler("valider_etape", "preparer", item="x", etape="fiche", tour=1)
    assert "non permis" in appeler("bloc_notes")


# --- Les outils ---


def test_avancement_et_recherche(faire, moi, appeler):
    a = appeler("avancement")
    etapes = [e["cle"] for e in a["etapes_d_un_tour"]]
    m = a["semestres"][0]["modules"][0]
    assert m["items_par_tours_finis"] == {"0": m["items"]} and m["prochain_partiel"] is None
    trouves = appeler("chercher_items", module=m["id"])
    assert trouves["total"] == m["items"]
    item = trouves["resultats"][0]
    hier = t.jour_local(t.maintenant()) - timedelta(days=1)
    for e in etapes:
        assert appeler("valider_etape", item=item["id"], etape=e, tour=1, jour=str(hier)) == {"fait": True}
    demain = hier + timedelta(days=2)
    vises = [{"module": m["id"], "tours": 2}]
    appeler("noter_partiel", nom="Partiels", jour=str(demain), modules=vises)
    s = appeler("avancement")["semestres"][0]
    assert s["en_cours"]
    m = s["modules"][0]
    assert m["items_par_tours_finis"] == {"0": m["items"] - 1, "1": 1}
    assert m["prochain_partiel"]["tours_restants"] == 2 * m["items"] - 1
    assert m["prochain_partiel"]["etapes_a_part_restantes"] == {"dp": m["items"]}
    assert a["etapes_a_part"] == [{"cle": "dp", "nom": "DP", "passages": 1, "apres": 3}]

    def ids(**criteres):
        return {
            x["id"] for x in appeler("chercher_items", module=m["id"], nombre=200, **criteres)["resultats"]
        }

    tous = ids()
    assert ids(moins_de=1) == ids(moins_de=1, etape=etapes[0]) == tous - {item["id"]}
    assert ids(pas_vus_depuis=str(hier)) == tous - {item["id"]}
    assert ids(pas_vus_depuis=str(demain)) == tous
    assert item["id"] in ids(texte=item["libelle"].upper()) and item["id"] in ids(texte=str(item["numero"]))
    assert ids(niveau="non_evalue") == tous
    assert appeler("chercher_items", nombre=1, debut=1)["resultats"][0]["id"] != item["id"]
    j = appeler("activite", debut=str(hier))["jours_travailles"]
    assert j == [{"jour": str(hier), "etapes": dict.fromkeys(etapes, 1), "tours_finis": 1}]


def test_seance_preparee_puis_faite(faire, moi, appeler, client):
    jour = t.jour_local(t.maintenant())
    a, b = (x["id"] for x in appeler("chercher_items", nombre=2)["resultats"])
    etape = appeler("avancement")["etapes_d_un_tour"][0]["cle"]
    ident = appeler("prevoir_seance", titre="Soir", jour=str(jour), items=[b, a], etapes=[etape])["id"]
    appeler("valider_etape", item=a, etape=etape, tour=1)
    (s,) = appeler("lire_planning")["seances"]
    assert [(i["id"], i["fait"]) for i in s["items"]] == [(b, False), (a, True)]
    assert s["par_assistant"] is True
    # Reprise sur le site, elle garde son origine ; une séance du site n'en a pas.
    faire(planning.noter_seance, moi, "Soir", jour, [a], (), ident)
    faire(planning.noter_seance, moi, "À moi", jour, [a])
    assert [x["par_assistant"] for x in faire(planning.lire, moi)["seances"]] == [True, False]
    appeler("retirer_du_planning", genre="seance", id=ident)
    assert len(appeler("lire_planning")["seances"]) == 1
    appeler("retirer_du_planning", genre="seance", id=ident, retablir=True)
    assert len(appeler("lire_planning")["seances"]) == 2


def test_periode_rythme_maitrise_annales(faire, moi, appeler):
    p = appeler("lire_planning")
    type_ = p["types_de_periode"][0]
    rang, rythme = next((n, r) for n, r in enumerate(p["rythmes_items_par_semaine"]) if r["items"])
    jours = {"debut": "2026-12-26", "fin": "2026-12-30"}
    appeler("noter_periode", type=type_["cle"], rythme=type_["rythme"], **jours)
    appeler("regler_rythme", rythme=rythme["cle"], items_par_semaine=7)
    p = appeler("lire_planning")
    assert p["periodes"][0]["debut"] == "2026-12-26" and p["rythmes_items_par_semaine"][rang]["items"] == 7
    item = appeler("chercher_items", nombre=1)["resultats"][0]
    niveau = appeler("avancement")["niveaux_de_maitrise"][0]["cle"]
    appeler("noter_maitrise", item=item["id"], niveau=niveau)
    assert appeler("chercher_items", niveau=niveau)["resultats"][0]["maitrise"] == niveau
    module = appeler("avancement")["semestres"][0]["modules"][0]
    annee = appeler("annales")["annees_suivies"][0]
    faire(suivi.noter_annale, moi, module["id"], annee, 1, 12.5)
    note = appeler("annales")["notes"][0]
    assert (note["module"], note["note"]) == (module["nom"], 12.5)


def test_textes_seulement_si_permis(faire, moi, appeler):
    item = appeler("chercher_items", nombre=1)["resultats"][0]["id"]
    faire(suivi.remarquer, moi, item, "à revoir")
    faire(suivi.ecrire_note, moi, "acheter des feutres")
    assert "remarque" not in appeler("chercher_items", nombre=1)["resultats"][0]
    assert appeler("chercher_items", textes=True, nombre=1)["resultats"][0]["remarque"] == "à revoir"
    assert appeler("bloc_notes", textes=True)["notes"][0]["texte"] == "acheter des feutres"


def test_importer_des_sdd(faire, moi, appeler, moteur):
    def sdd_du_programme():
        return {x["numero"]: x["libelle"] for x in faire(programmes.lire, moi)["ecos"]["sdd"]}

    liste = "Module 1\n14 - Perdre ses clés\n17 - Dormir debout\nligne perdue"
    for outil in SDD:
        assert "non permis" in appeler(outil, liste=liste, empreinte="x")
    vu = appeler("verifier_sdd", "lire", sdd=True, liste=liste)
    assert vu["modules"][0]["ajouts"] == [14, 17] and vu["ignorees"] == ["ligne perdue"]
    assert sdd_du_programme() == {}  # vérifier n'écrit rien
    autre = liste + "\n18 - Café froid"
    refus = appeler("importer_sdd", "lire", sdd=True, liste=autre, empreinte=vu["empreinte"])
    assert "Vérifie de nouveau" in refus and sdd_du_programme() == {}
    appeler("importer_sdd", "lire", sdd=True, liste=liste, empreinte=vu["empreinte"])
    assert sdd_du_programme() == {14: "Perdre ses clés", 17: "Dormir debout"}
    assert "Commence par" in appeler("verifier_sdd", "lire", sdd=True, liste="14 - Perdre ses clés")


def test_importer_des_sdd_reste_a_l_administration(faire, moi, programme):
    cle = faire(acces.creer, moi, "x", "cocher", True, True)
    assistant = faire(acces.ouvrir, cle)[0]
    faire(sdd.simuler, assistant, programme, "Module 1\n14 - A")
    for action in (comptes.lister, programmes.lister):  # ce droit n'ouvre rien d'autre
        with pytest.raises(Interdit):
            faire(action, assistant)
    sans = faire(acces.ouvrir, faire(acces.creer, moi, "x", "cocher", True))[0]
    with pytest.raises(Interdit):
        faire(sdd.simuler, sans, programme, "Module 1\n14 - A")
    # Le rôle se relit à chaque demande : redevenu simple membre, la clé perd ce droit.
    faire(lambda c: c.execute(t.utilisateur.update().values(role="membre")))
    with pytest.raises(Interdit):
        faire(sdd.simuler, faire(acces.ouvrir, cle)[0], programme, "Module 1\n14 - A")


def test_demandes_impossibles_expliquees(appeler):
    assert "jour" in appeler("prevoir_seance", titre="x", jour="demain", items=["x"])
    assert "programme" in appeler("prevoir_seance", titre="x", jour="2026-12-24", items=["x"])
    assert "Étapes possibles" in appeler("chercher_items", etape="sieste")
    assert "inconnu" in appeler("avancement", inconnu=1)
    assert appeler("activite", debut="2020-01-01", fin="2026-01-01").startswith("Demande entre")
    assert "inconnu" in appeler("supprimer_compte")


def test_tours_comptes_comme_le_site(faire, moi):
    """Une étape faite sans date compte, mais ne dit pas quel jour le tour s'est fini."""
    v = faire(Vue, moi)
    item, premiere = next(iter(v.lignes)), v.etapes[0]
    faire(suivi.completer, moi, [{"items": [item], "etapes": dict.fromkeys(v.etapes, 1)}])
    v = faire(Vue, moi)
    assert v.tours(item) == 1 and v.fin_du_tour(item, 1) is None
    jour = t.jour_local(t.maintenant())
    faire(suivi.dater, moi, item, premiere, 1, jour)
    v = faire(Vue, moi)
    assert v.fin_du_tour(item, 1) == jour and v.fin_du_tour(item, 2) is None


def test_une_cle_retiree_pendant_l_envoi_ne_sert_plus(client, faire, moi):
    cle = faire(acces.creer, moi, "Essai", "lire", True)
    corps = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}).encode()

    # Le retrait arrive entre l'ouverture de la demande et la fin de son corps.
    vrai = routes_assistant._ouvrir
    appels = []

    def ouvrir(moteur, cle):
        appels.append(cle)
        if len(appels) == 2:
            faire(acces.retirer, moi, faire(acces.lister, moi)[0]["id"])
        return vrai(moteur, cle)

    routes_assistant._ouvrir = ouvrir
    try:
        r = client.post("/mcp", content=corps, headers=porteur(cle))
    finally:
        routes_assistant._ouvrir = vrai
    assert r.status_code == 401


def test_un_envoi_qui_traine_est_abandonne(moteur, config, faire, moi, monkeypatch):
    monkeypatch.setattr(routes_assistant, "RECEPTION_MAX", 0.05, raising=False)
    cle = faire(acces.creer, moi, "Essai", "lire", False)
    envoyes, etapes = [], iter([{"type": "http.request", "body": b"{", "more_body": True}])

    async def recevoir():
        for message in etapes:
            return message
        await asyncio.sleep(1)
        return {"type": "http.request", "body": b"}", "more_body": False}

    async def envoyer(message):
        envoyes.append(message)

    scope = {"type": "http", "method": "POST", "path": "/mcp", "raw_path": b"/mcp", "query_string": b""}
    scope |= {"headers": [(b"authorization", f"Bearer {cle}".encode())], "client": ("test", 1)}
    scope |= {"scheme": "http", "server": ("test", 80), "root_path": "", "http_version": "1.1"}
    asyncio.run(creer_app(config)(scope, recevoir, envoyer))
    assert envoyes[0]["status"] == 408


def test_un_identifiant_de_message_impossible_est_refuse(client, faire, moi):
    cle = faire(acces.creer, moi, "Essai", "lire", False)
    corps = json.dumps({"jsonrpc": "2.0", "id": "\ud800", "method": "ping"})
    assert client.post("/mcp", content=corps, headers=porteur(cle)).status_code == 400


def test_un_nom_mal_code_est_refuse(client, faire, moi):
    cle = faire(acces.creer, moi, "Essai", "lire", False)
    demande = actuel("tools/call", {"name": "avancement"}, **{"Mcp-Name": "=?base64?é?=".encode("latin-1")})
    demande["headers"] |= porteur(cle)
    assert client.post("/mcp", **demande).status_code == 400
