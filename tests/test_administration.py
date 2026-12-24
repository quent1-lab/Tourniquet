import pytest
import sqlalchemy as sa
from conftest import MDP, SYSTEME, importer
from fastapi.testclient import TestClient

from tourniquet import base, cli, sauvegarde
from tourniquet.acteur import Acteur
from tourniquet.base import schema as t
from tourniquet.comptes import service as comptes
from tourniquet.erreurs import Conflit, Interdit, Introuvable, Invalide
from tourniquet.programme import corrections, importation, service
from tourniquet.web import creer_app


@pytest.fixture
def acteur(programme):
    return Acteur(None, "admin", programme)


def lire(moteur, programme):
    """Code du module et position de chaque item, par identifiant."""
    with base.lecture(moteur) as c:
        p = service.lire(c, Acteur("x", "membre", programme))
        codes = dict(c.execute(sa.select(t.module.c.id, t.module.c.code)).all())
    return {
        i["id"]: i | {"module": codes[m["id"]], "place": k}
        for s in p["semestres"]
        for m in s["modules"]
        for k, i in enumerate(m["items"])
    }


def ident(moteur, code, table=t.ligne, colonne="code_import"):
    with base.lecture(moteur) as c:
        return c.scalar(sa.select(table.c.id).where(table.c[colonne] == code))


def module(moteur, code):
    return ident(moteur, code, t.module, "code")


def faire(moteur, f, *args):
    with base.ecriture(moteur) as c:
        return f(c, *args)


ITEM = {
    "numero": 12,
    "libelle": "  Un   item ",
    "college": "Sommeil",
    "autres_colleges": ["Chirurgie générale, viscérale et digestive", "Sommeil"],
    "lien_lisa": "https://livret.uness.fr/lisa/2026/Une_fiche",
}


def test_corriger_deplacer_puis_revenir(moteur, programme, acteur):
    i, avant = ident(moteur, "M01-901-1"), lire(moteur, programme)
    faire(moteur, corrections.corriger, acteur, i, module(moteur, "M03"), ITEM)
    x = lire(moteur, programme)[i]
    assert (x["module"], x["numero"], x["libelle"], x["page_lisa"]) == ("M03", 12, "Un item", "Une_fiche")
    assert x["colleges"] == ["Sommeil", "Chirurgie générale, viscérale et digestive"]
    assert x["place"] == max(v["place"] for v in lire(moteur, programme).values() if v["module"] == "M03")
    # Remis comme avant, il reprend aussi sa place.
    a = avant[i]
    ancien = {k: a[k] for k in ("numero", "libelle")} | {
        "college": a["colleges"][0],
        "autres_colleges": a["colleges"][1:],
        "lien_lisa": a["page_lisa"] or "",
    }
    faire(moteur, corrections.corriger, acteur, i, module(moteur, "M01"), ancien)
    assert lire(moteur, programme) == avant


def test_une_correction_survit_a_l_import(moteur, programme, acteur, fichier):
    i = ident(moteur, "M01-901-1")
    faire(moteur, corrections.corriger, acteur, i, module(moteur, "M03"), ITEM)
    avant = lire(moteur, programme)
    assert importer(moteur, programme, fichier).vide
    assert lire(moteur, programme) == avant


def test_un_ajout_survit_a_l_import(moteur, programme, acteur, fichier):
    i = faire(moteur, corrections.ajouter, acteur, module(moteur, "M01"), ITEM)
    assert importer(moteur, programme, fichier).vide
    assert lire(moteur, programme)[i]["libelle"] == "Un item"
    # Sauf si le fichier retire son module : il n'aurait plus où apparaître.
    fichier["semestres"][0]["modules"].pop(0)
    r = importer(moteur, programme, fichier)
    assert i not in lire(moteur, programme) and any(a.get("libelle") == "Un item" for a in r.archivages)


def test_un_ajout_se_rattache_a_l_item_du_fichier(moteur, programme, acteur, fichier):
    i = faire(moteur, corrections.ajouter, acteur, module(moteur, "M01"), ITEM)
    items = fichier["semestres"][0]["modules"][0]["items"]
    items.append({"id": "M01-012-1", "numero": 12, "libelle": "Intitulé officiel"})
    with base.lecture(moteur) as c:
        r = importation.simuler(c, SYSTEME, programme, fichier)
    ancien = r.ressemblances[0]["anciens"][0]["code"]
    importer(moteur, programme, fichier, rattachements={"M01-012-1": ancien})
    apres = lire(moteur, programme)
    assert apres[i]["libelle"] == "Intitulé officiel" and len(apres) == 8


def test_un_retrait_survit_a_l_import(moteur, programme, acteur, fichier):
    i, avant = ident(moteur, "M01-901-1"), lire(moteur, programme)
    faire(moteur, corrections.retirer, acteur, i)
    r = importer(moteur, programme, fichier)
    assert r.vide and r.corrections[0]["champs"]["présence"]["ici"] == "retiré"
    assert i not in lire(moteur, programme)
    with base.lecture(moteur) as c:
        assert [x["id"] for x in corrections.retires(c, acteur)] == [i]
    faire(moteur, corrections.remettre, acteur, i)
    assert lire(moteur, programme) == avant
    faire(moteur, corrections.retirer, acteur, i)
    importer(moteur, programme, fichier, ecraser=True)
    assert lire(moteur, programme) == avant


def test_refus(moteur, programme, acteur):
    i, m = ident(moteur, "M01-901-1"), module(moteur, "M01")
    for faux in (
        {"libelle": " "},
        {"college": ""},
        {"lien_lisa": "https://ailleurs.fr/lisa/x"},
        {"numero": -1},
    ):
        with pytest.raises(Invalide):
            faire(moteur, corrections.corriger, acteur, i, m, ITEM | faux)
    with pytest.raises(Introuvable):
        faire(moteur, corrections.corriger, acteur, i, "inconnu", ITEM)
    with pytest.raises(Introuvable):
        faire(moteur, corrections.ajouter, Acteur(None, "admin", "autre"), m, ITEM)
    faire(moteur, corrections.retirer, acteur, i)
    with pytest.raises(Conflit):
        faire(moteur, corrections.corriger, acteur, i, m, ITEM)
    with base.ecriture(moteur) as c:
        c.execute(t.module.update().where(t.module.c.id == m).values(archive_le=t.maintenant()))
    with pytest.raises(Introuvable):
        faire(moteur, corrections.remettre, acteur, i)
    with base.lecture(moteur) as c:
        assert corrections.retires(c, acteur) == []


def test_reserve_a_l_administration(moteur, programme, config, admin):
    membre = Acteur("x", "membre", programme)
    for f, args in (
        (corrections.corriger, ("i", "m", ITEM)),
        (corrections.ajouter, ("m", ITEM)),
        (corrections.retirer, ("i",)),
        (corrections.remettre, ("i",)),
        (corrections.retires, ()),
        (comptes.lister, ()),
        (comptes.inviter, ("a@exemple.fr", programme)),
        (comptes.annuler_invitation, ("a@exemple.fr",)),
        (comptes.lien_mot_de_passe, ("admin@exemple.fr",)),
    ):
        with pytest.raises(Interdit):
            faire(moteur, f, membre, *args)


def test_invitations_par_l_api(moteur, programme, config, admin):
    entetes = {"Origin": "http://testserver"}
    with (
        TestClient(creer_app(config), headers=entetes) as chef,
        TestClient(creer_app(config), headers=entetes) as invite,
    ):
        api = "/api/v1"
        assert chef.get(f"{api}/admin/comptes").status_code == 401
        chef.post(f"{api}/connexion", json={"email": "admin@exemple.fr", "mot_de_passe": MDP})
        corps = {"email": "Sacha@exemple.fr"}
        premier = chef.post(f"{api}/admin/invitations", json=corps).json()["lien"]
        r = chef.post(f"{api}/admin/invitations", json=corps)
        assert r.headers["cache-control"] == "no-store"
        lien = r.json()["lien"]
        assert lien.startswith("http://testserver/#lien=") and lien != premier
        vu = chef.get(f"{api}/admin/comptes").json()
        assert [i["email"] for i in vu["invitations"]] == ["sacha@exemple.fr"]
        assert premier.split("=")[1] not in str(vu) and lien.split("=")[1] not in str(vu)

        def accepter(adresse):
            corps = {"jeton": adresse.split("=")[1], "nom": "Sacha", "mot_de_passe": MDP}
            return invite.post(f"{api}/liens/invitation", json=corps).status_code

        assert accepter(premier) == 404 and accepter(lien) == 204
        assert len(invite.get(f"{api}/programme").json()["semestres"]) > 0
        for url in ("comptes", "items/retires"):
            assert invite.get(f"{api}/admin/{url}").status_code == 403
        vu = chef.get(f"{api}/admin/comptes").json()
        assert vu["invitations"] == [] and [c["nom"] for c in vu["comptes"]] == ["Admin", "Sacha"]
        assert set(vu["comptes"][0]) == {"id", "email", "nom", "role", "cree_le"}

        annulee = chef.post(f"{api}/admin/invitations", json={"email": "alix@exemple.fr"}).json()["lien"]
        chef.post(f"{api}/admin/invitations/annulation", json={"email": "alix@exemple.fr"})
        assert accepter(annulee) == 404


def test_items_par_l_api(moteur, programme, config, admin):
    with TestClient(creer_app(config), headers={"Origin": "http://testserver"}) as chef:
        chef.post("/api/v1/connexion", json={"email": "admin@exemple.fr", "mot_de_passe": MDP})
        url, corps = "/api/v1/admin/items", ITEM | {"module": module(moteur, "M01")}
        i = chef.post(url, json=corps).json()["id"]
        assert chef.put(f"{url}/{i}", json=corps | {"libelle": "Autre"}).status_code == 204
        assert lire(moteur, programme)[i]["libelle"] == "Autre"
        assert chef.delete(f"{url}/{i}").status_code == 204
        assert [x["libelle"] for x in chef.get(f"{url}/retires").json()] == ["Autre"]
        assert chef.post(f"{url}/{i}/retablir").status_code == 204
        assert i in lire(moteur, programme)


def test_copie_hors_du_serveur(config, admin, moteur, programme, monkeypatch):
    url = "/api/v1/admin/copie"
    with TestClient(creer_app(config), headers={"Origin": "http://testserver"}) as chef:
        assert chef.get(url).status_code == 401
        chef.post("/api/v1/connexion", json={"email": "admin@exemple.fr", "mot_de_passe": MDP})
        assert chef.get(url).json() == {"le": None}
        monkeypatch.setattr(cli, "lire_config", lambda: config)
        assert cli.principal(["noter-copie"]) == 0
        assert chef.get(url).json()["le"][:16] == sauvegarde.derniere_copie(config).isoformat()[:16]
        config.copie_externe.write_text("abîmé")
        assert chef.get(url).json() == {"le": None}

        with base.ecriture(moteur) as c:
            jeton = comptes.inviter(c, SYSTEME, "sacha@exemple.fr", programme)
        session = comptes.accepter_invitation(moteur, jeton, "Sacha", MDP)
        chef.cookies.clear()
        assert chef.get(url, headers={"Cookie": f"session={session}"}).status_code == 403


def test_echec_de_mise_a_jour(config, admin, moteur, programme, monkeypatch):
    url = "/api/v1/admin/mise-a-jour"
    monkeypatch.setattr(cli, "lire_config", lambda: config)
    with TestClient(creer_app(config), headers={"Origin": "http://testserver"}) as chef:
        assert chef.get(url).status_code == 401
        chef.post("/api/v1/connexion", json={"email": "admin@exemple.fr", "mot_de_passe": MDP})
        assert chef.get(url).json() == {"echec": None}
        assert cli.principal(["noter-echec", "abc1234"]) == 0
        assert chef.get(url).json()["echec"]["version"] == "abc1234"
        config.echec_maj.write_text("abîmé")
        assert chef.get(url).json() == {"echec": {"version": None, "le": None}}
        assert cli.principal(["noter-echec"]) == 0
        assert chef.get(url).json() == {"echec": None}

        with base.ecriture(moteur) as c:
            jeton = comptes.inviter(c, SYSTEME, "sacha@exemple.fr", programme)
        session = comptes.accepter_invitation(moteur, jeton, "Sacha", MDP)
        chef.cookies.clear()
        assert chef.get(url, headers={"Cookie": f"session={session}"}).status_code == 403
