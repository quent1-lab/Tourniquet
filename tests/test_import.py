import pytest
import sqlalchemy as sa
from conftest import SYSTEME, importer

from tourniquet import base
from tourniquet.acteur import Acteur
from tourniquet.base import schema as t
from tourniquet.erreurs import Conflit, Interdit, Invalide
from tourniquet.programme import importation, service
from tourniquet.programme.fichier import lire, page_lisa


def lignes(moteur):
    with base.lecture(moteur) as c:
        return {r.code_import: r for r in c.execute(sa.select(t.ligne))}


def items(fichier):
    return {i["id"]: i for s in fichier["semestres"] for m in s["modules"] for i in m["items"]}


def module(fichier, numero):
    return next(m for s in fichier["semestres"] for m in s["modules"] if m["numero"] == numero)


def test_second_import_identique_ne_change_rien(moteur, programme, fichier):
    avant = lignes(moteur)
    r = importer(moteur, programme, fichier)
    assert r.vide and not r.identites and r.items == 7
    assert lignes(moteur) == avant


def test_item_deplace_et_renomme_garde_son_identifiant(moteur, programme, fichier):
    avant = lignes(moteur)
    item = module(fichier, 1)["items"].pop(0)
    item["libelle"] = "Tenir son planning"
    module(fichier, 3)["items"].append(item)
    r = importer(moteur, programme, fichier)
    apres = lignes(moteur)
    assert {k: v.id for k, v in apres.items()} == {k: v.id for k, v in avant.items()}
    assert apres["M01-901-1"].module_id == avant["M03-904-1"].module_id
    assert [i["apres"]["libelle"] for i in r.identites] == ["Tenir son planning"]


def test_item_retire_est_archive_puis_revient(moteur, programme, fichier):
    avant = lignes(moteur)
    retire = module(fichier, 1)["items"].pop(1)
    importer(moteur, programme, fichier)
    assert lignes(moteur)[retire["id"]].archive_le is not None
    assert len(lignes(moteur)) == len(avant)
    module(fichier, 1)["items"].insert(1, retire)
    r = importer(moteur, programme, fichier)
    assert len(r.retours) == 1
    assert lignes(moteur)[retire["id"]].id == avant[retire["id"]].id
    assert lignes(moteur)[retire["id"]].archive_le is None


def test_code_regenere_est_signale_puis_rattache(moteur, programme, fichier):
    avant = lignes(moteur)["M01-902-1"].id
    items(fichier)["M01-902-1"]["id"] = "M03-902-1"
    with base.lecture(moteur) as c:
        r = importation.simuler(c, SYSTEME, programme, fichier)
    assert r.ressemblances[0]["nouveau"]["code"] == "M03-902-1"
    assert [a["code"] for a in r.ressemblances[0]["anciens"]] == ["M01-902-1"]
    r = importer(moteur, programme, fichier, rattachements={"M03-902-1": "M01-902-1"})
    assert not r.ajouts and not r.archivages
    assert lignes(moteur)["M03-902-1"].id == avant


def test_deux_items_de_meme_numero_permutes(moteur, programme, fichier):
    avant = lignes(moteur)
    a, b = "M03-904-1", "M03-904-2"
    i = items(fichier)
    i[a]["libelle"], i[b]["libelle"] = i[b]["libelle"], i[a]["libelle"]
    with base.lecture(moteur) as c:
        r = importation.simuler(c, SYSTEME, programme, fichier)
    assert len(r.identites) == 2  # signalé : les cases changeraient d'item
    importer(moteur, programme, fichier, rattachements={a: b, b: a})
    apres = lignes(moteur)
    assert apres[a].id == avant[b].id and apres[a].libelle == avant[b].libelle
    assert apres[b].id == avant[a].id


def test_correction_manuelle_survit_au_reimport(moteur, programme, fichier):
    code = "M01-903-1"
    with base.ecriture(moteur) as c:
        c.execute(t.ligne.update().where(t.ligne.c.code_import == code).values(libelle="Corrigé ici"))
    assert importer(moteur, programme, fichier).vide
    assert lignes(moteur)[code].libelle == "Corrigé ici"
    items(fichier)[code]["libelle"] = "Nouveau du fichier"
    r = importer(moteur, programme, fichier)
    assert r.corrections[0]["champs"]["libelle"]["fichier"] == "Nouveau du fichier"
    assert lignes(moteur)[code].libelle == "Corrigé ici"
    importer(moteur, programme, fichier, ecraser=True)
    assert lignes(moteur)[code].libelle == "Nouveau du fichier"


def test_ligne_corrigee_vers_un_module_retire_reste_visible(moteur, programme, fichier):
    with base.ecriture(moteur) as c:
        cible = c.scalar(sa.select(t.module.c.id).where(t.module.c.code == "M02"))
        c.execute(t.ligne.update().where(t.ligne.c.code_import == "M01-903-1").values(module_id=cible))
    fichier["semestres"][0]["modules"].pop(1)
    importer(moteur, programme, fichier)
    with base.lecture(moteur) as c:
        p = service.lire(c, Acteur("x", "membre", programme))
    assert sum(len(m["items"]) for s in p["semestres"] for m in s["modules"]) == 5


def test_sans_la_bonne_empreinte_rien_ne_s_applique(moteur, programme, fichier):
    avant = lignes(moteur)
    with base.lecture(moteur) as c:
        r = importation.simuler(c, SYSTEME, programme, fichier)
    module(fichier, 1)["items"].pop()
    with pytest.raises(Conflit), base.ecriture(moteur) as c:
        importation.appliquer(c, SYSTEME, programme, fichier, r.empreinte)
    assert lignes(moteur) == avant


def test_lecture_du_programme(moteur, programme):
    with base.lecture(moteur) as c:
        p = service.lire(c, Acteur("x", "membre", programme))
    m1, m2 = p["semestres"][0]["modules"]
    assert (m1["teinte"], m1["ton"]) == (245, "base")
    assert m1["items"][0]["colleges"] == ["Organisation", "Sommeil"]
    assert m1["items"][1]["page_lisa"] == "Exemple_de_fiche"
    assert m2["items"][1]["numero"] is None and m2["items"][1]["colleges"] == []


def test_import_reserve_a_l_administration(moteur, programme, fichier):
    for acteur in (
        Acteur("x", "membre", programme),
        Acteur("x", "admin", portees=frozenset({"programme:lire"})),
    ):
        with pytest.raises(Interdit), base.lecture(moteur) as c:
            importation.simuler(c, acteur, programme, fichier)


def test_fichier_invalide(fichier):
    items(fichier)["M01-902-1"]["id"] = "M01-901-1"
    with pytest.raises(Invalide, match="deux fois"):
        importation.lire(fichier)
    for mauvais in ([], {}, {"semestres": [1]}, {"semestres": []}):
        with pytest.raises(Invalide):
            importation.lire(mauvais)


def test_page_lisa():
    attendu = "Brûlé,_membres_et/ou_main"
    for lien in (
        "https://sides.uness.fr/lisa/Br%C3%BBl%C3%A9,_membres_et/ou_main",
        "https://livret.uness.fr/lisa/2026/Brûlé,_membres_et/ou_main",
    ):
        assert page_lisa(lien) == attendu
    for lien in ("javascript:alert(1)", "https://ailleurs.fr/lisa/X", "http://livret.uness.fr/lisa/X"):
        with pytest.raises(Invalide):
            page_lisa(lien)


@pytest.mark.parametrize("champ, valeur", [("libelle", "\ud800"), ("lien_lisa", "https://[x/lisa/a")])
def test_un_texte_ou_un_lien_illisible_est_refuse(fichier, champ, valeur):
    fichier["semestres"][0]["modules"][0]["items"][0][champ] = valeur
    with pytest.raises(Invalide):
        lire(fichier)
