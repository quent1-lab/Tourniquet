import copy
import json
import os
import shutil
from pathlib import Path

import pytest
import sqlalchemy as sa
from argon2 import PasswordHasher

from tourniquet import base
from tourniquet.acteur import Acteur
from tourniquet.comptes import secrets
from tourniquet.comptes import service as comptes
from tourniquet.config import Config
from tourniquet.programme import importation, service

FICTIF = json.loads((Path(__file__).parent.parent / "exemples/programme-fictif.json").read_text())
MDP = "un mot de passe long"
SYSTEME = Acteur.systeme()
# Pour passer les essais sur PostgreSQL : adresse d'une base jetable, vidée à chaque essai.
AUTRE_BASE = os.environ.get("TOURNIQUET_ESSAI_BASE", "")

# Hachage au coût minimal : les essais n'en vérifient pas la lenteur.
secrets._hacheur = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)
secrets._LEURRE = secrets._hacheur.hash("leurre")


@pytest.fixture
def fichier():
    return copy.deepcopy(FICTIF)


@pytest.fixture
def config(tmp_path):
    return Config(dossier=tmp_path, base=AUTRE_BASE, adresse="http://testserver", sauvegarde_minutes=0)


@pytest.fixture(scope="session")
def modele(tmp_path_factory):
    fichier = tmp_path_factory.mktemp("modele") / "tourniquet.db"
    base.migrer(f"sqlite:///{fichier}")
    return fichier


@pytest.fixture
def moteur(config, modele):
    if AUTRE_BASE:
        m = base.creer_moteur(AUTRE_BASE)
        with m.begin() as c:
            c.execute(sa.text("DROP SCHEMA public CASCADE"))
            c.execute(sa.text("CREATE SCHEMA public"))
        m.dispose()
        base.migrer(AUTRE_BASE)
    else:
        shutil.copy(modele, config.dossier / "tourniquet.db")
    m = base.creer_moteur(config.url_base)
    yield m
    m.dispose()


def importer(moteur, programme, fichier, **options):
    with base.ecriture(moteur) as c:
        r = importation.simuler(c, SYSTEME, programme, fichier, **options)
        importation.appliquer(c, SYSTEME, programme, fichier, r.empreinte, **options)
    return r


@pytest.fixture
def programme(moteur, fichier):
    with base.ecriture(moteur) as c:
        ident = service.creer(c, SYSTEME, "Faculté fictive", "Programme fictif")
    importer(moteur, ident, fichier)
    return ident


@pytest.fixture
def admin(moteur, programme):
    with base.ecriture(moteur) as c:
        return comptes.creer_admin(c, SYSTEME, "admin@exemple.fr", "Admin", MDP, programme)
