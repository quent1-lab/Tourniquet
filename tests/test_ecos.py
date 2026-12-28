"""ECOS : import des SDD, suivi commun à leurs modules, et aucune fuite parmi les items."""

from datetime import date

import pytest
import sqlalchemy as sa
from conftest import MDP, SYSTEME, importer
from fastapi.testclient import TestClient
from test_profil import JOUR, ORIGINE, faire, feuilles, ids, moi  # noqa: F401

from tourniquet import base
from tourniquet.acteur import Acteur
from tourniquet.assistant.outils import Vue, avancement
from tourniquet.base import schema as t
from tourniquet.comptes import service as comptes
from tourniquet.erreurs import Conflit, Interdit, Introuvable, Invalide
from tourniquet.planning import service as planning
from tourniquet.profil import export
from tourniquet.profil import service as profil
from tourniquet.programme import corrections, sdd
from tourniquet.programme import service as programmes
from tourniquet.suivi import service as suivi
from tourniquet.web import creer_app

LISTE = """SDD Module 1 :
14- Perdre ses clés
17 - Dormir debout
Module 2
Module 3
14- Perdre ses clés
\t18\tCafé froid
"""


@pytest.fixture
def lister(faire, programme):  # noqa: F811
    def _lister(texte):
        r = faire(sdd.simuler, SYSTEME, programme, texte)
        return faire(sdd.appliquer, SYSTEME, programme, texte, r["empreinte"])

    return _lister


@pytest.fixture
def vues(faire, moi, lister):  # noqa: F811
    lister(LISTE)
    return {x["numero"]: x["id"] for x in faire(programmes.lire, moi)["ecos"]["sdd"]}


def par_module(faire, moi):  # noqa: F811
    """{ nom du module: numéros }, pour les modules remplis."""
    p = faire(programmes.lire, moi)
    noms = {m["id"]: m["nom"] for s in p["semestres"] for m in s["modules"]}
    numeros = {x["id"]: x["numero"] for x in p["ecos"]["sdd"]}
    modules = [m for a in p["ecos"]["annees"] for m in a["modules"] if m["sdd"]]
    return {noms[m["id"]]: [numeros[x] for x in m["sdd"]] for m in modules}


def test_lire_une_liste_collee():
    modules, ignorees = sdd.lire_liste("SDD Module 3 :\n• 14- A\n15. B\n16\tC : d\nUn mot perdu\nModule 4\n")
    assert modules == {3: {14: "A", 15: "B", 16: "C : d"}} and ignorees == ["Un mot perdu"]
    for texte in ("", "Module 3", "14- A", "Module 3\n14- A\nModule 5\n14- B", "Module 3\n14- " + "a" * 501):
        with pytest.raises(Invalide):
            sdd.lire_liste(texte)


def test_une_sdd_dans_deux_modules_n_a_qu_un_suivi(faire, moi, vues):  # noqa: F811
    assert par_module(faire, moi) == {"Module 1": [14, 17], "Module 3": [14, 18]}
    faire(suivi.valider, moi, vues[14], "ecos_fiche", 1, JOUR)
    faire(suivi.evaluer, moi, vues[14], "acquis")
    lu = faire(suivi.lire, moi)
    assert lu["etapes"][vues[14]] == {"ecos_fiche": [JOUR]} and lu["niveaux"] == {vues[14]: "acquis"}
    assert (lu["dernier"], lu["derniere_sdd"]) == (None, vues[14])


def test_reimporter_garde_les_cases(faire, moi, lister, vues, moteur, programme, fichier):  # noqa: F811
    for n in vues:
        faire(suivi.valider, moi, vues[n], "ecos_qcm", 1, JOUR)
    avant = faire(suivi.lire, moi)["etapes"]
    assert faire(sdd.simuler, SYSTEME, programme, LISTE)["vide"]
    # Le module 1 seul : 14 le quitte mais reste au 3 ; 17 change de libellé ; le 3 ne bouge pas.
    r = lister("Module 1\n17- Dormir assis\n19- Courir")
    assert r["renommees"] == [{"numero": 17, "avant": "Dormir debout", "apres": "Dormir assis"}]
    assert (r["modules"][0]["ajouts"], r["modules"][0]["retraits"], r["archivees"]) == ([19], [14], [])
    assert par_module(faire, moi) == {"Module 1": [17, 19], "Module 3": [14, 18]}
    # Retirée partout : archivée, puis de retour avec ses cases.
    assert [x["numero"] for x in lister("Module 3\n18- Café froid")["archivees"]] == [14]
    with pytest.raises(Introuvable):
        faire(suivi.valider, moi, vues[14], "ecos_qcm", 2, JOUR)
    lister(LISTE)
    assert par_module(faire, moi)["Module 3"] == [14, 18]
    # Réimporter le programme n'y touche pas.
    fichier["semestres"][0]["modules"][0]["items"].pop()
    importer(moteur, programme, fichier)
    assert par_module(faire, moi)["Module 1"] == [14, 17]
    assert faire(suivi.lire, moi)["etapes"] == avant


def test_import_refuse(faire, moi, programme, lister):  # noqa: F811
    with pytest.raises(Invalide, match="module 99"):
        faire(sdd.simuler, SYSTEME, programme, "Module 99\n14- A")
    membre = Acteur(moi.utilisateur_id, "membre", programme)
    with pytest.raises(Interdit):
        faire(sdd.simuler, membre, programme, LISTE)
    r = faire(sdd.simuler, SYSTEME, programme, LISTE)
    lister("Module 1\n20- Autre")
    with pytest.raises(Conflit):
        faire(sdd.appliquer, SYSTEME, programme, LISTE, r["empreinte"])


def test_items_et_sdd_ne_se_melangent_pas(faire, moi, ids, vues):  # noqa: F811
    item = ids["M01-901-1"]
    for ligne, etape in ((item, "ecos_fiche"), (vues[14], "fiche")):
        with pytest.raises(Introuvable):
            faire(suivi.valider, moi, ligne, etape, 1, JOUR)
        with pytest.raises(Introuvable):
            faire(suivi.completer, moi, [{"items": [ligne], "etapes": {etape: 1}}])
    with pytest.raises(Introuvable):
        faire(planning.noter_seance, moi, "S", JOUR, [vues[14]])
    with pytest.raises(Introuvable):
        faire(planning.noter_seance, moi, "S", JOUR, [item], ["ecos_fiche"])
    with pytest.raises(Introuvable):
        faire(corrections.retirer, moi, vues[14])


def test_les_items_ignorent_les_ecos(faire, moi, ids, lister):  # noqa: F811
    """Ce que voient l'accueil, le planning et l'assistant est le même avec et sans SDD travaillées."""

    def vu():
        p, r, s = faire(programmes.lire, moi), faire(profil.reglages, moi), faire(suivi.lire, moi)
        a = faire(avancement, moi, None)
        items = {i["id"] for x in p["semestres"] for m in x["modules"] for i in m["items"]}
        faits = {i: e for i, e in s["etapes"].items() if i in items}
        return p["semestres"], r["etapes"], r["passages"], faits, s["dernier"], a, faire(planning.lire, moi)

    faire(suivi.valider, moi, ids["M01-901-1"], "fiche", 1, JOUR)
    avant = vu()
    nombre = faire(programmes.lister, moi)[0]["items"]
    lister(LISTE)
    numeros = {x["numero"]: x["id"] for x in faire(programmes.lire, moi)["ecos"]["sdd"]}
    lot = [{"items": list(numeros.values()), "etapes": {"ecos_fiche": 4, "ecos_entrainement": 4}}]
    faire(suivi.completer, moi, lot)
    faire(suivi.valider, moi, numeros[14], "ecos_qcm", 1, JOUR)
    assert vu() == avant
    assert faire(programmes.lister, moi)[0]["items"] == nombre
    assert not set(numeros.values()) & set(faire(Vue, moi).lignes)
    assert len(faire(suivi.lire, moi)["etapes"][numeros[14]]["ecos_entrainement"]) == 2  # son nombre à elle
    vu_lot = faire(suivi.dernier_lot, moi)
    assert (vu_lot["items"], vu_lot["sdd"]) == (0, 3)


def test_note_d_un_entrainement(faire, moi, ids, vues, moteur, programme):  # noqa: F811
    e, sdd14 = "ecos_entrainement", vues[14]

    def notes():
        return [(x["passage"], x["note"], x["bareme"]) for x in faire(suivi.lire, moi)["notes_etapes"]]

    with pytest.raises(Introuvable):
        faire(suivi.noter, moi, sdd14, e, 1, 12)  # pas encore validé
    for p in (1, 2):
        faire(suivi.valider, moi, sdd14, e, p, JOUR)
    assert notes() == []  # facultative
    faire(suivi.noter, moi, sdd14, e, 1, 11)
    faire(suivi.noter, moi, sdd14, e, 2, 13.456)
    assert notes() == [(1, 11, 20), (2, 13.46, 20)]
    for note in (-1, 20.5):
        with pytest.raises(Invalide):
            faire(suivi.noter, moi, sdd14, e, 1, note)
    faire(suivi.valider, moi, sdd14, "ecos_qcm", 1, JOUR)
    faire(suivi.valider, moi, ids["M01-901-1"], "fiche", 1, JOUR)
    for ligne, etape in ((sdd14, "ecos_qcm"), (ids["M01-901-1"], "fiche")):
        with pytest.raises(Invalide):
            faire(suivi.noter, moi, ligne, etape, 1, 12)
    autre = faire(comptes.creer_admin, SYSTEME, "b@exemple.fr", "B", MDP, programme)
    with pytest.raises(Introuvable):
        faire(suivi.noter, Acteur(autre, "admin", programme), sdd14, e, 1, 12)
    entete, *lignes = feuilles(faire(export.classeur, moi))["ECOS"]
    assert {"Entraînement, note 1", "Entraînement, note 2"} <= set(entete)
    assert lignes[0][-2:] == [11, 13.46]  # ni maîtrise ni remarque après elles
    faire(suivi.dater, moi, sdd14, e, 1, None)
    faire(suivi.noter, moi, sdd14, e, 1, None)
    assert notes() == [(2, 13.46, 20)]
    faire(suivi.retirer, moi, sdd14, e, 2)
    faire(suivi.valider, moi, sdd14, e, 2, JOUR)
    assert notes() == []  # la note est partie avec son tour


def test_une_note_suit_son_tour_quand_un_ajout_groupe_se_defait(faire, moi, vues):  # noqa: F811
    e = "ecos_entrainement"
    lot = faire(suivi.completer, moi, [{"items": [vues[17]], "etapes": {e: 1}}])
    faire(suivi.valider, moi, vues[17], e, 2, JOUR)
    faire(suivi.noter, moi, vues[17], e, 2, 9)
    faire(suivi.defaire, moi, lot)
    assert [(x["passage"], x["note"]) for x in faire(suivi.lire, moi)["notes_etapes"]] == [(1, 9)]


def test_reglages_separes(faire, moi, vues):  # noqa: F811
    faire(profil.regler, moi, tours={"ecos_entrainement": 3})
    r = faire(profil.reglages, moi)
    assert [e["passages"] for e in r["ecos"]["etapes"]] == [4, 4, 3] and r["ecos"]["passages"] == 4
    # Une page d'avant ECOS envoie ses étapes et un seul nombre : les ECOS n'y perdent rien.
    faire(profil.regler, moi, etapes=["fiche"], passages=2)
    r = faire(profil.reglages, moi)
    assert [e["passages"] for e in r["ecos"]["etapes"]] == [4, 4, 3] and r["passages"] == 2
    with pytest.raises(Invalide):
        faire(profil.regler, moi, etapes=["ecos_fiche"])


def test_jour_des_ecos_sans_effet_sur_le_reste(faire, moi, config, moteur):  # noqa: F811
    avant = faire(planning.lire, moi)
    ident = faire(planning.noter_ecos, moi, JOUR)
    apres = faire(planning.lire, moi)
    assert apres.pop("ecos") == [{"id": ident, "jour": JOUR}] and avant.pop("ecos") == []
    assert apres == avant  # ni partiel, ni période : les objectifs s'en déduisent
    assert ["ECOS"] == [x[0] for x in feuilles(faire(export.classeur, moi))["Planning"][1:]]
    faire(planning.noter_ecos, moi, date(2026, 2, 1), ident)
    faire(planning.retirer_ecos, moi, ident)
    assert faire(planning.lire, moi)["ecos"] == []
    faire(planning.retirer_ecos, moi, ident, retire=False)
    assert faire(planning.lire, moi)["ecos"][0]["jour"] == date(2026, 2, 1)
    with TestClient(creer_app(config), headers=ORIGINE) as a:
        a.post("/api/v1/connexion", json={"email": "admin@exemple.fr", "mot_de_passe": MDP})
        neuf = a.post("/api/v1/planning/ecos", json={"jour": "2026-03-01"}).json()["id"]
        assert a.put(f"/api/v1/planning/ecos/{neuf}", json={"jour": "2026-03-02"}).status_code == 204
        assert a.delete(f"/api/v1/planning/ecos/{neuf}").status_code == 204
        assert len(a.get("/api/v1/planning").json()["ecos"]) == 1
        autre = faire(comptes.creer_admin, SYSTEME, "b@exemple.fr", "B", MDP, moi.programme_id)
    with pytest.raises(Introuvable):
        faire(planning.noter_ecos, Acteur(autre, "admin", moi.programme_id), JOUR, ident)


def test_export_a_part(faire, moi, vues):  # noqa: F811
    faire(suivi.valider, moi, vues[14], "ecos_entrainement", 1, JOUR)
    faire(suivi.remarquer, moi, vues[14], "à refaire")
    f = feuilles(faire(export.classeur, moi))
    entetes, *lignes = f["ECOS"]
    assert entetes[3:13] == [
        f"{e}, tour {n}" for e, k in (("Fiche", 4), ("QCM", 4), ("Entraînement", 2)) for n in range(1, k + 1)
    ]
    assert lignes[0][:3] == ["Module 1, Module 3", 14, "Perdre ses clés"] and lignes[0][-1] == "à refaire"
    assert len(lignes) == 3 and "Perdre ses clés" not in str(f["Items"])


def test_import_par_l_api(config, admin, programme):
    with TestClient(creer_app(config), headers=ORIGINE) as a:
        u = f"/api/v1/admin/programmes/{programme}/sdd"
        assert a.post(f"{u}/simulation", json={"texte": LISTE}).status_code == 401
        a.post("/api/v1/connexion", json={"email": "admin@exemple.fr", "mot_de_passe": MDP})
        r = a.post(f"{u}/simulation", json={"texte": LISTE}).json()
        assert r["sdd"] == 3 and not r["vide"]
        corps = {"texte": LISTE, "empreinte": r["empreinte"]}
        assert a.post(f"{u}/import", json=corps).status_code == 200
        p = a.get("/api/v1/programme").json()
        assert len(p["ecos"]["sdd"]) == 3 and p["reglages"]["ecos"]["passages"] == 4


def test_son_programme_vient_d_abord(faire, moi):  # noqa: F811
    faire(programmes.creer, SYSTEME, "A, avant dans l'alphabet", "Autre")
    assert [p["id"] == moi.programme_id for p in faire(programmes.lister, moi)] == [True, False]


def test_la_base_refuse_un_melange(moteur, programme, ids):  # noqa: F811
    for valeurs in ({"type": "sdd"}, {"module_id": None}, {"type": "autre"}):
        with pytest.raises(sa.exc.IntegrityError), base.ecriture(moteur) as c:
            c.execute(t.ligne.update().where(t.ligne.c.id == ids["M01-901-1"]).values(**valeurs))
