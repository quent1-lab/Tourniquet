from datetime import date, timedelta

import pytest
import sqlalchemy as sa
from conftest import MDP, SYSTEME, importer
from fastapi.testclient import TestClient

from tourniquet import base
from tourniquet.acteur import Acteur
from tourniquet.base import schema as t
from tourniquet.comptes import service as comptes
from tourniquet.erreurs import Interdit, Introuvable, Invalide
from tourniquet.planning import service
from tourniquet.programme import service as programmes
from tourniquet.web import creer_app

JOUR = date(2026, 2, 5)


@pytest.fixture
def modules(moteur, programme):
    with base.lecture(moteur) as c:
        m = t.module.c
        return dict(c.execute(sa.select(m.code, m.id).where(m.programme_id == programme)).all())


@pytest.fixture
def moi(admin, programme):
    return Acteur(admin, "admin", programme)


@pytest.fixture
def faire(moteur):
    def _faire(fonction, *arguments, **options):
        with base.ecriture(moteur) as c:
            return fonction(c, *arguments, **options)

    return _faire


def items(planning):
    return {r["cle"]: r["items"] for r in planning["rythmes"]}


def test_partiel_ajoute_modifie_retire_retabli(faire, moi, modules):
    a, b = modules["M01"], modules["M02"]
    ident = faire(service.noter_partiel, moi, " Partiels ", JOUR, {a: 3, b: 2})
    attendu = {"id": ident, "nom": "Partiels", "jour": JOUR, "debut": None, "modules": {a: 3, b: 2}}
    assert faire(service.lire, moi)["partiels"] == [attendu]
    faire(service.noter_partiel, moi, "Partiels", JOUR, {b: 1}, ident)
    assert faire(service.lire, moi)["partiels"] == [attendu | {"modules": {b: 1}}]
    faire(service.retirer_partiel, moi, ident)
    assert faire(service.lire, moi)["partiels"] == []
    with pytest.raises(Introuvable):
        faire(service.noter_partiel, moi, "x", JOUR, {a: 1}, ident)
    faire(service.retirer_partiel, moi, ident, retire=False)
    assert faire(service.lire, moi)["partiels"] == [attendu | {"modules": {b: 1}}]


def test_partiel_impossible_refuse(faire, moi, modules):
    a = modules["M01"]
    loin = date.today() + timedelta(days=4 * 366)
    for nom, jour, visees in (
        ("", JOUR, {a: 1}),
        ("x" * 61, JOUR, {a: 1}),
        ("x", JOUR, {}),
        ("x", JOUR, {a: 0}),
        ("x", JOUR, {a: 5}),
        ("x", loin, {a: 1}),
    ):
        with pytest.raises(Invalide):
            faire(service.noter_partiel, moi, nom, jour, visees)
    with pytest.raises(Introuvable):
        faire(service.noter_partiel, moi, "x", JOUR, {"inconnu": 1})
    assert faire(service.lire, moi)["partiels"] == []


def test_periodes_dans_l_ordre_d_ajout(faire, moi):
    """La dernière ajoutée l'emporte à l'écran : retirer puis rétablir ne change pas l'ordre."""
    un = faire(service.noter_periode, moi, "revisions", JOUR, JOUR, "renforce")
    deux = faire(service.noter_periode, moi, "stage", date(2026, 1, 1), JOUR, "moitie")
    faire(service.retirer_periode, moi, un)
    faire(service.retirer_periode, moi, un, retiree=False)
    lues = faire(service.lire, moi)["periodes"]
    assert [p["id"] for p in lues] == [un, deux]
    assert lues[0] == {"id": un, "type": "revisions", "debut": JOUR, "fin": JOUR, "rythme": "renforce"}
    with pytest.raises(Invalide):
        faire(service.noter_periode, moi, "stage", JOUR, date(2026, 1, 1), "moitie")
    with pytest.raises(Invalide):
        faire(service.noter_periode, moi, "sieste", JOUR, JOUR, "moitie")
    with pytest.raises(Introuvable):
        faire(service.noter_periode, moi, "stage", JOUR, JOUR, "fou")


def test_rythme_seul_l_ecart_est_garde(faire, moi, moteur):
    faire(service.regler_rythmes, moi, {"moitie": 15, "normal": 20})
    assert items(faire(service.lire, moi)) == {"aucun": 0, "moitie": 15, "normal": 20, "renforce": 45}
    with base.ecriture(moteur) as c:
        c.execute(t.rythme.update().where(t.rythme.c.cle == "moitie").values(par_semaine=12))
    assert items(faire(service.lire, moi))["moitie"] == 12
    faire(service.regler_rythmes, moi, {"normal": 30})
    with base.lecture(moteur) as c:
        assert not c.scalar(sa.select(sa.func.count()).select_from(t.rythme_choisi))
    for refus, erreur in (
        ({"normal": 0}, Invalide),
        ({"normal": 201}, Invalide),
        ({"aucun": 5}, Introuvable),
    ):
        with pytest.raises(erreur):
            faire(service.regler_rythmes, moi, refus)


@pytest.fixture
def lignes(moteur, programme):
    with base.lecture(moteur) as c:
        li = t.ligne.c
        return c.scalars(
            sa.select(li.id).where(li.programme_id == programme, li.archive_le.is_(None)).order_by(li.id)
        ).all()


def test_seance_ajoutee_modifiee_retiree(faire, moi, lignes):
    a, b, d = lignes[:3]
    ident = faire(service.noter_seance, moi, " Cardio ", JOUR, [d, a, d], ["qcm", "fiche", "qcm"])
    attendu = {
        "id": ident,
        "titre": "Cardio",
        "jour": JOUR,
        "etapes": ["fiche", "qcm"],
        "par_assistant": False,
        "lignes": [d, a],
    }
    assert faire(service.lire, moi)["seances"] == [attendu]
    faire(service.noter_seance, moi, "Cardio", JOUR, [b], (), ident)
    nouveau = attendu | {"etapes": [], "lignes": [b]}
    assert faire(service.lire, moi)["seances"] == [nouveau]
    faire(service.retirer_seance, moi, ident)
    assert faire(service.lire, moi)["seances"] == []
    faire(service.retirer_seance, moi, ident, retiree=False)
    assert faire(service.lire, moi)["seances"] == [nouveau]


def test_seance_impossible_refusee(faire, moi, lignes):
    for titre, choix, etape, erreur in (
        ("", lignes[:1], None, Invalide),
        ("x", [], None, Invalide),
        ("x", [str(n) for n in range(51)], None, Invalide),
        ("x", [lignes[0], "inconnu"], None, Introuvable),
        ("x", lignes[:1], "sieste", Introuvable),
    ):
        with pytest.raises(erreur):
            faire(service.noter_seance, moi, titre, JOUR, choix, [etape] if etape else ())
    assert faire(service.lire, moi)["seances"] == []


def test_seance_sans_les_items_retires_du_programme(faire, moi, moteur, lignes):
    faire(service.noter_seance, moi, "x", JOUR, lignes[:2])
    for reste in (lignes[1:2], None):
        with base.ecriture(moteur) as c:
            retire = lignes[0] if reste else lignes[1]
            c.execute(t.ligne.update().where(t.ligne.c.id == retire).values(archive_le=t.maintenant()))
        assert [x["lignes"] for x in faire(service.lire, moi)["seances"]] == ([reste] if reste else [])


def test_portee_de_lecture_ne_permet_pas_d_ecrire(faire, admin, programme, modules, lignes):
    lecteur = Acteur(admin, "admin", programme, frozenset({"suivi:lire"}))
    assert faire(service.lire, lecteur)["partiels"] == []
    for action in (
        (service.noter_partiel, "x", JOUR, {modules["M01"]: 1}),
        (service.noter_periode, "stage", JOUR, JOUR, "moitie"),
        (service.noter_seance, "x", JOUR, lignes[:1]),
        (service.retirer_partiel, 1),
        (service.retirer_seance, 1),
        (service.regler_rythmes, {"normal": 20}),
    ):
        with pytest.raises(Interdit):
            faire(action[0], lecteur, *action[1:])


def test_supprimer_un_compte_efface_son_planning(faire, moi, modules, lignes, moteur, config, programme):
    faire(comptes.creer_admin, SYSTEME, "autre@exemple.fr", "Autre", MDP, programme)
    faire(service.noter_partiel, moi, "x", JOUR, {modules["M01"]: 1})
    faire(service.noter_periode, moi, "stage", JOUR, JOUR, "moitie")
    faire(service.noter_seance, moi, "x", JOUR, lignes[:2], ["qcm"])
    faire(service.regler_rythmes, moi, {"normal": 20})
    faire(comptes.supprimer, SYSTEME, "admin@exemple.fr", config.supprimes)
    with base.lecture(moteur) as c:
        for table in (
            t.partiel,
            t.partiel_module,
            t.periode,
            t.rythme_choisi,
            t.seance,
            t.seance_etape,
            t.seance_ligne,
        ):
            assert not c.scalar(sa.select(sa.func.count()).select_from(table)), table.name


def test_module_d_un_autre_programme_refuse(faire, moteur, moi, fichier):
    autre = faire(programmes.creer, SYSTEME, "Autre faculté", "Autre")
    importer(moteur, autre, fichier)
    with base.lecture(moteur) as c:
        etranger = c.scalar(sa.select(t.module.c.id).where(t.module.c.programme_id == autre))
        ligne = c.scalar(sa.select(t.ligne.c.id).where(t.ligne.c.programme_id == autre))
    with pytest.raises(Introuvable):
        faire(service.noter_seance, moi, "x", JOUR, [ligne])
    with pytest.raises(Introuvable):
        faire(service.noter_partiel, moi, "x", JOUR, {etranger: 1})


def test_deux_comptes_ne_partagent_rien(config, admin, programme, modules, lignes, faire):
    faire(comptes.creer_admin, SYSTEME, "b@exemple.fr", "B", MDP, programme)
    app, origine, u = creer_app(config), {"Origin": "http://testserver"}, "/api/v1/planning"
    partiel = {"nom": "A", "jour": "2026-02-05", "modules": {modules["M01"]: 2}}
    periode = {"type": "stage", "debut": "2026-01-05", "fin": "2026-01-18", "rythme": "moitie"}
    seance = {
        "titre": "S",
        "jour": "2026-01-05",
        "etape": "qcm",
        "lignes": lignes[:2],
    }
    with TestClient(app, headers=origine) as a, TestClient(app, headers=origine) as b:
        for client, email in ((a, "admin@exemple.fr"), (b, "b@exemple.fr")):
            client.post("/api/v1/connexion", json={"email": email, "mot_de_passe": MDP})
        chemins = {
            f"{u}/{nom}/{a.post(f'{u}/{nom}', json=corps).json()['id']}": corps
            for nom, corps in (("partiels", partiel), ("periodes", periode), ("seances", seance))
        }
        assert a.put(f"{u}/rythmes", json={"items": {"normal": 20}}).status_code == 204
        avant = a.get(u).json()
        assert avant["partiels"][0]["modules"] == partiel["modules"] and len(avant["periodes"]) == 1
        assert avant["seances"][0]["lignes"] == lignes[:2]
        assert avant["seances"][0]["etapes"] == ["qcm"]  # `etape` seul : l'interface d'avant
        vide = b.get(u).json()
        assert vide["partiels"] == vide["periodes"] == vide["seances"] == [] and items(vide)["normal"] == 30
        for chemin, corps in chemins.items():
            assert b.put(chemin, json=corps).status_code == 404
            b.delete(chemin)
            assert b.post(f"{chemin}/retablir").status_code == 404
        assert a.get(u).json() == avant
        assert TestClient(app, headers=origine).get(u).status_code == 401


def test_debut_des_revisions(faire, moi, modules):
    a = modules["M01"]
    ident = faire(service.noter_partiel, moi, "x", JOUR, {a: 1}, debut=JOUR - timedelta(days=9))
    assert faire(service.lire, moi)["partiels"][0]["debut"] == JOUR - timedelta(days=9)
    with pytest.raises(Invalide):
        faire(service.noter_partiel, moi, "x", JOUR, {a: 1}, ident, JOUR)
    faire(service.noter_partiel, moi, "x", JOUR, {a: 1}, ident)
    assert faire(service.lire, moi)["partiels"][0]["debut"] is None
