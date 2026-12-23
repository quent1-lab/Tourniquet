from datetime import date, timedelta

import pytest
import sqlalchemy as sa
from conftest import MDP, SYSTEME, importer
from fastapi.testclient import TestClient

from tourniquet import base
from tourniquet.acteur import Acteur
from tourniquet.base import schema as t
from tourniquet.comptes import service as comptes
from tourniquet.erreurs import Conflit, Interdit, Introuvable, Invalide
from tourniquet.suivi import service
from tourniquet.web import creer_app

JOUR = date(2026, 1, 5)


@pytest.fixture
def ids(moteur, programme):
    with base.lecture(moteur) as c:
        lignes = dict(c.execute(sa.select(t.ligne.c.code_import, t.ligne.c.id)).all())
        modules = dict(c.execute(sa.select(t.module.c.code, t.module.c.id)).all())
    return lignes | modules


@pytest.fixture
def moi(admin, programme):
    return Acteur(admin, "admin", programme)


@pytest.fixture
def faire(moteur):
    def _faire(fonction, *arguments, **options):
        with base.ecriture(moteur) as c:
            return fonction(c, *arguments, **options)

    return _faire


def test_tours_dans_l_ordre(faire, moi, ids):
    item = ids["M01-901-1"]
    with pytest.raises(Conflit):
        faire(service.valider, moi, item, "qcm", 2, JOUR)
    for passage in (1, 2, 3, 4):
        faire(service.valider, moi, item, "qcm", passage, JOUR)
    with pytest.raises(Conflit):
        faire(service.valider, moi, item, "qcm", 5, JOUR)
    with pytest.raises(Conflit):
        faire(service.retirer, moi, item, "qcm", 2)
    faire(service.retirer, moi, item, "qcm", 4)
    faire(service.retirer, moi, item, "qcm", 4)  # déjà retiré : sans effet
    assert faire(service.lire, moi)["etapes"] == {item: {"qcm": [JOUR] * 3}}


def test_second_appareil_n_ecrase_pas_la_date(faire, moi, ids):
    item = ids["M01-901-1"]
    faire(service.valider, moi, item, "fiche", 1, JOUR)
    faire(service.valider, moi, item, "fiche", 1, JOUR + timedelta(days=9))
    assert faire(service.lire, moi)["etapes"][item]["fiche"] == [JOUR]
    faire(service.dater, moi, item, "fiche", 1, JOUR + timedelta(days=9))
    assert faire(service.lire, moi)["etapes"][item]["fiche"] == [JOUR + timedelta(days=9)]
    with pytest.raises(Invalide):
        faire(service.dater, moi, item, "fiche", 1, date.today() + timedelta(days=5))


def test_lignes_de_meme_numero_independantes(faire, moi, ids):
    """L'item 904 a deux lignes dans un module, le 901 une dans deux modules."""
    faire(service.valider, moi, ids["M03-904-1"], "fiche", 1, JOUR)
    faire(service.valider, moi, ids["M01-901-1"], "fiche", 1, JOUR)
    assert set(faire(service.lire, moi)["etapes"]) == {ids["M03-904-1"], ids["M01-901-1"]}


def test_maitrise_garde_son_historique(faire, moi, ids, moteur):
    item = ids["M01-901-1"]
    for niveau in ("a_revoir", "a_revoir", "acquis"):
        faire(service.evaluer, moi, item, niveau)
    assert faire(service.lire, moi)["niveaux"] == {item: "acquis"}
    faire(service.evaluer, moi, item, None)
    assert faire(service.lire, moi)["niveaux"] == {}
    with base.lecture(moteur) as c:
        assert c.scalar(sa.select(sa.func.count()).select_from(t.maitrise)) == 3


def test_remarque(faire, moi, ids):
    item = ids["M01-901-1"]
    faire(service.remarquer, moi, item, "  à revoir <b>vite</b> ")
    assert faire(service.lire, moi)["remarques"] == {item: "à revoir <b>vite</b>"}
    faire(service.remarquer, moi, item, "  ")
    assert faire(service.lire, moi)["remarques"] == {}


def test_plusieurs_notes_par_session_et_retablissement(faire, moi, ids):
    notes = [faire(service.noter_annale, moi, ids["M01"], "2024-2025", 1, n) for n in (9.5, 12, 14)]
    faire(service.retirer_annale, moi, notes[1])
    assert [a["note"] for a in faire(service.lire, moi)["annales"]] == [9.5, 14]
    faire(service.retirer_annale, moi, notes[1], retiree=False)
    assert [a["note"] for a in faire(service.lire, moi)["annales"]] == [9.5, 12, 14]  # à sa place
    for annee, session, note in (("1999-2000", 1, 10), ("2024-2025", 3, 10), ("2024-2025", 1, 20.5)):
        with pytest.raises(Invalide):
            faire(service.noter_annale, moi, ids["M01"], annee, session, note)


def test_note_retiree_disparait_apres_un_jour(faire, moi, moteur):
    vieille, recente = (faire(service.ecrire_note, moi, x) for x in ("vieille", "récente"))
    faire(service.retirer_note, moi, vieille)
    with base.ecriture(moteur) as c:
        c.execute(t.bloc_note.update().values(supprime_le=t.maintenant() - timedelta(days=2)))
        c.execute(t.bloc_note.update().where(t.bloc_note.c.id == recente).values(supprime_le=None))
    faire(service.retirer_note, moi, recente)
    with base.lecture(moteur) as c:
        assert c.scalars(sa.select(t.bloc_note.c.texte)).all() == ["récente"]


def test_item_deplace_garde_ses_cases_et_item_retire_les_conserve(
    faire, moi, ids, moteur, programme, fichier
):
    for code in ("M01-901-1", "M01-902-1"):
        faire(service.valider, moi, ids[code], "fiche", 1, JOUR)
    m1, m3 = fichier["semestres"][0]["modules"][0], fichier["semestres"][1]["modules"][0]
    m3["items"].append(m1["items"].pop(0))
    retire = m1["items"].pop(0)
    importer(moteur, programme, fichier)
    assert ids["M01-901-1"] in faire(service.lire, moi)["etapes"]
    with pytest.raises(Introuvable):
        faire(service.valider, moi, ids["M01-902-1"], "fiche", 2, JOUR)
    m1["items"].insert(0, retire)
    importer(moteur, programme, fichier)
    assert faire(service.lire, moi)["etapes"][ids["M01-902-1"]]["fiche"] == [JOUR]


def test_portee_de_lecture_ne_permet_pas_d_ecrire(faire, admin, programme, ids):
    lecteur = Acteur(admin, "admin", programme, frozenset({service.LIRE}), "jeton")
    faire(service.lire, lecteur)
    for action in (
        (service.valider, ids["M01-901-1"], "fiche", 1, JOUR),
        (service.evaluer, ids["M01-901-1"], "acquis"),
        (service.remarquer, ids["M01-901-1"], "x"),
        (service.noter_annale, ids["M01"], "2024-2025", 1, 10),
        (service.ecrire_note, "x"),
        (service.retirer_note, 1),
        (service.retirer_annale, 1),
    ):
        with pytest.raises(Interdit):
            faire(action[0], lecteur, *action[1:])


def test_supprimer_un_compte_efface_son_suivi(faire, moi, ids, moteur, config, programme):
    faire(comptes.creer_admin, SYSTEME, "autre@exemple.fr", "Autre", MDP, programme)
    faire(service.valider, moi, ids["M01-901-1"], "fiche", 1, JOUR)
    faire(service.evaluer, moi, ids["M01-901-1"], "acquis")
    faire(service.remarquer, moi, ids["M01-901-1"], "x")
    faire(service.noter_annale, moi, ids["M01"], "2024-2025", 1, 10)
    faire(service.ecrire_note, moi, "x")
    faire(comptes.supprimer, SYSTEME, "admin@exemple.fr", config.supprimes)
    with base.lecture(moteur) as c:
        for table in (t.realisation, t.maitrise, t.remarque, t.note_annale, t.bloc_note):
            assert not c.scalar(sa.select(sa.func.count()).select_from(table)), table.name


def test_deux_comptes_ne_partagent_rien(moteur, config, admin, programme, ids, faire):
    """Par l'API : B refait toutes les requêtes de A avec les identifiants de A."""
    faire(comptes.creer_admin, SYSTEME, "b@exemple.fr", "B", MDP, programme)
    app = creer_app(config)
    item, origine = ids["M01-901-1"], {"Origin": "http://testserver"}
    with TestClient(app, headers=origine) as a, TestClient(app, headers=origine) as b:
        for client, email in ((a, "admin@exemple.fr"), (b, "b@exemple.fr")):
            client.post("/api/v1/connexion", json={"email": email, "mot_de_passe": MDP})
        u = "/api/v1/suivi"
        corps = {"passage": 1, "date": "2026-01-05"}
        assert a.post(f"{u}/items/{item}/etapes/fiche", json=corps).status_code == 204
        assert a.put(f"{u}/items/{item}/maitrise", json={"niveau": "acquis"}).status_code == 204
        assert a.put(f"{u}/items/{item}/remarque", json={"texte": "à moi"}).status_code == 204
        annale = {"module": ids["M01"], "annee": "2024-2025", "session": 1, "note": 12.5}
        n = a.post(f"{u}/annales", json=annale).json()["id"]
        k = a.post(f"{u}/notes", json={"texte": "à moi"}).json()["id"]
        avant = a.get(u).json()
        assert avant["dernier"] == item and avant["notes"][0]["texte"] == "à moi"

        vide = b.get(u).json()
        assert not any(vide.values())
        assert b.delete(f"{u}/items/{item}/etapes/fiche/1").status_code == 204  # rien à retirer chez B
        assert b.put(f"{u}/items/{item}/etapes/fiche/1", json={"date": None}).status_code == 404
        assert b.put(f"{u}/items/{item}/remarque", json={"texte": ""}).status_code == 204
        assert b.put(f"{u}/items/{item}/maitrise", json={"niveau": None}).status_code == 204
        for chemin in (f"annales/{n}", f"notes/{k}"):
            b.delete(f"{u}/{chemin}")
            assert b.post(f"{u}/{chemin}/retablir").status_code == 404
        assert b.put(f"{u}/notes/{k}", json={"texte": "piraté"}).status_code == 404
        assert a.get(u).json() == avant

        for methode, chemin in (("get", u), ("post", f"{u}/notes"), ("delete", f"{u}/notes/{k}")):
            assert getattr(TestClient(app, headers=origine), methode)(chemin).status_code in (401, 422)


def test_item_d_un_autre_programme_refuse(faire, moteur, moi, fichier):
    from tourniquet.programme import service as programmes

    autre = faire(programmes.creer, SYSTEME, "Autre faculté", "Autre")
    importer(moteur, autre, fichier)
    with base.lecture(moteur) as c:
        ligne = c.scalar(sa.select(t.ligne.c.id).where(t.ligne.c.programme_id == autre))
        module = c.scalar(sa.select(t.module.c.id).where(t.module.c.programme_id == autre))
        noms = c.scalars(sa.select(t.college.c.nom)).all()
    with pytest.raises(Introuvable):
        faire(service.valider, moi, ligne, "fiche", 1, JOUR)
    with pytest.raises(Introuvable):
        faire(service.noter_annale, moi, module, "2024-2025", 1, 10)
    assert len(noms) == len(set(noms)) == 3  # collèges partagés, pas recopiés
