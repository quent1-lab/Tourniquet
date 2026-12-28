import io
import re
import zipfile
from datetime import date, timedelta
from pathlib import Path
from xml.etree import ElementTree

import pytest
import sqlalchemy as sa
from conftest import MDP, SYSTEME, importer
from fastapi.testclient import TestClient

from tourniquet import base
from tourniquet.acteur import Acteur
from tourniquet.base import schema as t
from tourniquet.comptes import service as comptes
from tourniquet.erreurs import Conflit, Interdit, Introuvable, Invalide
from tourniquet.planning import service as planning
from tourniquet.profil import export, service
from tourniquet.suivi import service as suivi
from tourniquet.web import creer_app

JOUR = date(2026, 1, 5)
ORIGINE = {"Origin": "http://testserver"}


@pytest.fixture
def ids(moteur, programme):
    with base.lecture(moteur) as c:
        lignes = dict(c.execute(sa.select(t.ligne.c.code_import, t.ligne.c.id)).all())
        return lignes | dict(c.execute(sa.select(t.module.c.code, t.module.c.id)).all())


@pytest.fixture
def moi(admin, programme):
    return Acteur(admin, "admin", programme)


@pytest.fixture
def faire(moteur):
    def _faire(fonction, *arguments, **options):
        with base.ecriture(moteur) as c:
            return fonction(c, *arguments, **options)

    return _faire


def compter(moteur, table):
    with base.lecture(moteur) as c:
        return c.scalar(sa.select(sa.func.count()).select_from(table))


def test_cinquieme_tour_garde_quand_on_revient(faire, moi, ids):
    item = ids["M01-901-1"]
    faire(service.regler, moi, passages=5)
    for passage in range(1, 6):
        faire(suivi.valider, moi, item, "fiche", passage, JOUR)
    faire(service.regler, moi, passages=4)
    assert faire(service.reglages, moi)["passages"] == 4
    with pytest.raises(Conflit):
        faire(suivi.valider, moi, item, "fiche", 6, JOUR)
    faire(service.regler, moi, passages=5)
    assert faire(suivi.lire, moi)["etapes"][item]["fiche"] == [JOUR] * 5


def test_seuls_les_ecarts_sont_enregistres(faire, moi, moteur):
    """Une valeur remise au réglage commun suit de nouveau ce qui change pour tous."""
    ecarts = {
        "tours": {"fiche": 6, "dp": 2},
        "apres": {"dp": 2},
        "etapes": ["fiche"],
        "annees": ["2024-2025"],
    }
    faire(service.regler, moi, **ecarts)
    communs = {"tours": {"fiche": 4, "qcm": 4, "dp": 1}, "apres": {"dp": 3}, "etapes": ["fiche", "qcm", "dp"]}
    annees = ["2022-2023", "2023-2024", "2024-2025", "2025-2026"]
    faire(service.regler, moi, **communs, annees=annees)
    for table in (t.etape_masquee, t.etape_reglee, t.annee_choisie):
        assert compter(moteur, table) == 0, table.name
    with base.ecriture(moteur) as c:
        c.execute(t.etape.update().values(passages=3))
    assert faire(service.reglages, moi)["passages"] == 3


def test_chaque_etape_a_son_nombre_de_tours(faire, moi, ids):
    item = ids["M01-901-1"]
    faire(service.regler, moi, tours={"dp": 2})
    r = faire(service.reglages, moi)
    assert (r["passages"], {e["cle"]: e["passages"] for e in r["etapes"]}) == (
        4,
        {"fiche": 4, "qcm": 4, "dp": 2},
    )
    for passage in (1, 2):
        faire(suivi.valider, moi, item, "dp", passage, JOUR)
    with pytest.raises(Conflit):
        faire(suivi.valider, moi, item, "dp", 3, JOUR)
    # « 4 partout » s'arrête au nombre de chaque étape.
    autre = ids["M01-902-1"]
    faire(suivi.completer, moi, [{"items": [autre], "etapes": {"fiche": 4, "dp": 4}, "niveau": None}])
    faits = faire(suivi.lire, moi)["etapes"][autre]
    assert (len(faits["fiche"]), len(faits["dp"])) == (4, 2)
    # Masquée, l'étape la plus longue ne compte plus ; elle retrouve son nombre en revenant.
    faire(service.regler, moi, tours={"fiche": 6}, etapes=["qcm", "dp"])
    assert faire(service.reglages, moi)["passages"] == 4
    faire(service.regler, moi, etapes=["fiche", "qcm", "dp"])
    assert faire(service.reglages, moi)["passages"] == 6


def test_dp_a_part(faire, moi):
    """Le DP ne fixe pas le nombre de tours, et son moment se règle sans toucher à son nombre."""

    def dp():
        e = faire(service.reglages, moi)["etapes"][-1]
        return e["passages"], e["apres"], e["a_part"]

    assert dp() == (1, 3, True)
    faire(service.regler, moi, tours={"dp": 6}, apres={"dp": 2})
    assert dp() == (6, 2, True) and faire(service.reglages, moi)["passages"] == 4
    faire(service.regler, moi, tours={"dp": 1})
    assert dp() == (1, 2, True)
    faire(service.regler, moi, apres={"dp": 3})
    assert dp() == (1, 3, True)
    # Suivi seul, il fait le tour : sinon il n'y aurait plus rien à boucler.
    faire(service.regler, moi, tours={"dp": 2}, etapes=["dp"])
    assert dp() == (2, 3, False) and faire(service.reglages, moi)["passages"] == 2


def test_page_d_avant_les_tours_par_etape(faire, moi):
    """Elle envoie un seul nombre : accepté tant qu'il n'écrase pas des nombres différents."""
    faire(service.regler, moi, passages=5)
    assert [e["passages"] for e in faire(service.reglages, moi)["etapes"]] == [5, 5, 1]  # le DP est à part
    faire(service.regler, moi, tours={"qcm": 2})
    with pytest.raises(Conflit, match="recharge"):
        faire(service.regler, moi, passages=4)
    assert faire(service.lire, moi)["etapes"][1]["passages"] == 2


def test_etape_masquee_garde_ses_donnees(faire, moi, ids):
    faire(suivi.valider, moi, ids["M01-901-1"], "dp", 1, JOUR)
    faire(service.regler, moi, etapes=["qcm", "fiche"])
    assert [e["cle"] for e in faire(service.reglages, moi)["etapes"]] == ["fiche", "qcm"]
    assert [e["suivie"] for e in faire(service.lire, moi)["etapes"]] == [True, True, False]
    faire(service.regler, moi, etapes=["fiche", "qcm", "dp"])
    assert faire(suivi.lire, moi)["etapes"][ids["M01-901-1"]]["dp"] == [JOUR]


def test_annee_ajoutee_puis_notee(faire, moi, ids, monkeypatch):
    monkeypatch.setattr(t, "maintenant", lambda: base.schema.datetime(2026, 12, 24, tzinfo=base.schema.UTC))
    proposees = faire(service.lire, moi)["annees"]
    assert proposees[-1] == {"nom": "2026-2027", "suivie": False}
    with pytest.raises(Invalide):
        faire(suivi.noter_annale, moi, ids["M01"], "2026-2027", 1, 10)
    faire(service.regler, moi, annees=["2025-2026", "2026-2027"])
    faire(suivi.noter_annale, moi, ids["M01"], "2026-2027", 1, 10)
    assert faire(service.reglages, moi)["annees"] == ["2025-2026", "2026-2027"]
    assert faire(service.lire, moi)["annees"][-1]["nom"] == "2026-2027"  # pas d'année à venir


def test_reglages_refuses(faire, moi, moteur, fichier):
    from tourniquet.programme import service as programmes

    for valeurs in (
        {"passages": 0},
        {"passages": 9},
        {"passages": None},
        {"tours": {}},
        {"tours": None},
        {"tours": {"inconnue": 2}},
        {"tours": {"dp": 0}},
        {"tours": {"dp": 9}},
        {"apres": {"dp": 0}},
        {"apres": {"dp": 9}},
        {"apres": {"fiche": 2}},
        {"apres": {"ecos_entrainement": 1}},
        {"apres": {}},
        {"sessions": 5},
        {"etapes": []},
        {"etapes": ["inconnue"]},
        {"annees": []},
        {"annees": ["2050-2051"]},
    ):
        with pytest.raises(Invalide):
            faire(service.regler, moi, **valeurs)
    with pytest.raises(Invalide):
        faire(service.choisir_style, moi, "x")
    autre = faire(programmes.creer, SYSTEME, "Autre faculté", "Autre")
    importer(moteur, autre, fichier)
    with base.lecture(moteur) as c:
        ailleurs = c.scalar(sa.select(t.semestre.c.id).where(t.semestre.c.programme_id == autre))
    with pytest.raises(Introuvable):
        faire(service.regler, moi, semestre=ailleurs)
    lecteur = Acteur(moi.utilisateur_id, "membre", moi.programme_id, frozenset({service.LIRE}), "jeton")
    with pytest.raises(Interdit):
        faire(service.regler, lecteur, passages=3)
    with pytest.raises(Interdit):
        faire(service.choisir_style, lecteur, "nuit")


def test_semestre_archive_oublie(faire, moi, moteur):
    choisi = faire(service.lire, moi)["semestres"][0]["id"]
    faire(service.regler, moi, semestre=choisi)
    assert faire(service.reglages, moi)["semestre"] == choisi
    with base.ecriture(moteur) as c:
        c.execute(t.semestre.update().where(t.semestre.c.id == choisi).values(archive_le=t.maintenant()))
    assert faire(service.reglages, moi)["semestre"] is None


def test_chaque_style_a_ses_couleurs():
    css = (Path(base.__file__).parent.parent / "statique/css/styles.css").read_text()
    assert set(re.findall(r"\[data-style=(\w+)\]\{", css)) == set(service.STYLES)


def feuilles(contenu: bytes) -> dict[str, list[list[str]]]:
    n = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    z = zipfile.ZipFile(io.BytesIO(contenu))
    textes = [
        "".join(x.text or "" for x in s.iter(n + "t"))
        for s in ElementTree.fromstring(z.read("xl/sharedStrings.xml"))
    ]
    noms = [s.get("name") for s in ElementTree.fromstring(z.read("xl/workbook.xml")).iter(n + "sheet")]
    rendu = {}
    for k, nom in enumerate(noms, 1):
        feuille = ElementTree.fromstring(z.read(f"xl/worksheets/sheet{k}.xml"))
        assert not list(feuille.iter(n + "f")), "formule"
        rendu[nom] = [
            [
                textes[int(c.find(n + "v").text)] if c.get("t") == "s" else float(c.find(n + "v").text)
                for c in ligne
            ]
            for ligne in feuille.iter(n + "row")
        ]
    return rendu


def test_export_complet_et_sans_formule(faire, moi, ids, moteur, programme, fichier, config):
    faire(comptes.creer_admin, SYSTEME, "b@exemple.fr", "B", MDP, programme)
    with base.lecture(moteur) as c:
        autre = Acteur(
            c.scalar(sa.select(t.utilisateur.c.id).where(t.utilisateur.c.nom == "B")), "admin", programme
        )
    faire(suivi.remarquer, autre, ids["M01-901-1"], "secret de B")
    faire(suivi.ecrire_note, autre, "secret de B")

    faire(service.regler, moi, passages=5, tours={"dp": 5})
    for p in range(1, 6):
        faire(suivi.valider, moi, ids["M01-901-1"], "dp", p, JOUR)
    faire(suivi.remarquer, moi, ids["M01-901-1"], '=HYPERLINK("http://x")')
    faire(suivi.evaluer, moi, ids["M01-902-1"], "acquis")
    faire(suivi.noter_annale, moi, ids["M01"], "2024-2025", 1, 12.5)
    faire(suivi.ecrire_note, moi, "https://exemple.fr")
    faire(planning.noter_partiel, moi, "Partiels", JOUR, {ids["M01"]: 2})
    faire(planning.noter_periode, autre, "vacances", JOUR, JOUR, "aucun")
    # Ce que les réglages masquent et ce qui a quitté le programme restent dans l'export.
    faire(service.regler, moi, passages=2, etapes=["fiche"])
    fichier["semestres"][0]["modules"][0]["items"].pop(1)
    importer(moteur, programme, fichier)

    f = feuilles(faire(export.classeur, moi))
    entetes, *items = f["Items"]
    assert "DP, tour 5" in entetes and "Fiche, tour 5" in entetes
    premier = items[0]
    assert premier.count(float((JOUR - date(1899, 12, 30)).days)) == 5
    assert premier[-1] == '=HYPERLINK("http://x")'
    assert any("(retiré du programme)" in str(x) for ligne in items for x in ligne)
    assert f["Annales"][1][1:5] == ["2024-2025", 1, 12.5, 20]
    assert f["Planning"][1][:2] == ["Partiel", "Partiels"] and f["Planning"][1][-1].endswith(" : 2 tours")
    assert len(f["Planning"]) == 2
    assert f["Bloc-notes"][1][1] == "https://exemple.fr" and len(f["Bloc-notes"]) == 2
    assert f["Historique maîtrise"][1][-1] == "Acquis"
    assert "secret de B" not in str(f)


def test_profil_par_l_api(moteur, config, admin, programme, faire):
    faire(comptes.creer_admin, SYSTEME, "b@exemple.fr", "B", MDP, programme)
    app = creer_app(config)
    with TestClient(app, headers=ORIGINE) as a, TestClient(app, headers=ORIGINE) as b:
        assert a.get("/api/v1/profil/export").status_code == 401
        for client, email in ((a, "admin@exemple.fr"), (b, "b@exemple.fr")):
            client.post("/api/v1/connexion", json={"email": email, "mot_de_passe": MDP})
        assert a.put("/api/v1/profil/style", json={"style": "nuit"}).status_code == 204
        assert a.put("/api/v1/profil/reglages", json={"passages": 6}).status_code == 204
        assert a.put("/api/v1/profil/reglages", json={"sessions": 3}).status_code == 204
        for client, style, passages, sessions in ((a, "nuit", 6, 3), (b, None, 4, 2)):
            assert client.get("/api/v1/etat").json()["compte"]["style"] == style
            r = client.get("/api/v1/programme").json()["reglages"]
            assert (r["passages"], r["sessions"]) == (passages, sessions)
        r = a.get("/api/v1/profil/export")
        assert "attachment" in r.headers["content-disposition"] and r.content[:2] == b"PK"


def test_supprimer_son_compte(moteur, config, admin, programme, faire):
    app = creer_app(config)
    with TestClient(app, headers=ORIGINE) as a:
        a.post("/api/v1/connexion", json={"email": "admin@exemple.fr", "mot_de_passe": MDP})
        a.put("/api/v1/profil/reglages", json={"passages": 6, "etapes": ["qcm"], "annees": ["2024-2025"]})
        u = "/api/v1/profil/suppression"
        assert a.post(u, json={"mot_de_passe": "faux"}).status_code == 403
        assert a.post(u, json={"mot_de_passe": MDP}).status_code == 409  # dernier administrateur
        assert compter(moteur, t.utilisateur) == 1
        faire(comptes.creer_admin, SYSTEME, "b@exemple.fr", "B", MDP, programme)
        assert a.post(u, json={"mot_de_passe": MDP}).status_code == 204
        assert a.get("/api/v1/etat").json()["compte"] is None
    assert compter(moteur, t.utilisateur) == 1
    for table in (t.reglage, t.etape_masquee, t.etape_reglee, t.annee_choisie, t.session):
        assert compter(moteur, table) == 0, table.name
    assert admin in config.supprimes.read_text()


def test_copies_automatiques_ne_depassent_pas_un_mois(tmp_path):
    from tourniquet.sauvegarde import trier

    maintenant = base.schema.maintenant()
    noms = {}
    for motif, age in (("continue", 40), ("continue", 35), ("avant-migration", 31), ("avant-migration", 3)):
        f = tmp_path / f"{maintenant - timedelta(days=age):%Y%m%dT%H%M%S%f}Z-{motif}.db"
        f.touch()
        noms[motif, age] = f
    manuelle = tmp_path / f"{maintenant - timedelta(days=90):%Y%m%dT%H%M%S%f}Z-manuelle.db"
    manuelle.touch()
    trier(tmp_path, maintenant)
    # La dernière copie reste, même vieille : le site a pu ne pas servir.
    assert set(tmp_path.iterdir()) == {noms["continue", 35], noms["avant-migration", 3], manuelle}
