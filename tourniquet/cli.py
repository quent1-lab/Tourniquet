"""Ligne de commande : installer, servir, administrer, sauvegarder."""

import argparse
import getpass
import json
import sys
from pathlib import Path

from tourniquet import __version__, base, envoi, miseajour, sauvegarde
from tourniquet.acteur import Acteur
from tourniquet.comptes import service as comptes
from tourniquet.config import Config, lire_config
from tourniquet.erreurs import Erreur, Invalide
from tourniquet.programme import importation
from tourniquet.programme import service as programmes

SYSTEME = Acteur.systeme()


def _mot_de_passe() -> str:
    if not sys.stdin.isatty():
        return sys.stdin.readline().rstrip("\n")
    premier = getpass.getpass("Mot de passe : ")
    if premier != getpass.getpass("Encore une fois : "):
        raise Invalide("Les deux mots de passe diffèrent.")
    return premier


def _programme(c, ident: str | None) -> str:
    connus = programmes.lister(c, SYSTEME)
    if ident:
        programmes.verifier(c, ident)
        return ident
    if len(connus) != 1:
        raise Invalide("Précisez --programme (voir : tourniquet programmes).")
    return connus[0]["id"]


def mettre_a_jour(config: Config, _) -> None:
    copie = sauvegarde.mettre_a_jour(config)
    print("Base à jour." + (f" Copie d'avant : {copie}" if copie else ""))


def servir(config: Config, a) -> None:
    import uvicorn

    from tourniquet.web import creer_app

    uvicorn.run(creer_app(config), host=a.hote, port=a.port, proxy_headers=False, server_header=False)


def creer_programme(config: Config, a) -> None:
    with base.ecriture(a.moteur) as c:
        print(programmes.creer(c, SYSTEME, a.faculte, a.nom))


def lister_programmes(config: Config, a) -> None:
    with base.lecture(a.moteur) as c:
        for p in programmes.lister(c, SYSTEME):
            print(f"{p['id']}  {p['faculte']}, {p['nom']} : {p['items']} items")


def _afficher(r: importation.Rapport) -> None:
    detail = ", ".join(f"{nom} {n}" for nom, n in r.par_semestre.items())
    print(f"{r.items} items dans le fichier : {detail}")
    print(
        f"{len(r.ajouts)} ajouts, {len(r.changements)} changements, "
        f"{len(r.archivages)} retraits, {len(r.retours)} retours"
    )
    if r.identites:
        print("\nLe numéro ou l'intitulé change ; les cases cochées suivent la ligne :")
        for i in r.identites:
            avant, apres = i["avant"], i["apres"]
            print(f"  {avant['code']}  {avant['numero']} {avant['libelle']}")
            print(f"    devient  {apres['numero']} {apres['libelle']}")
    if r.ressemblances:
        print("\nItems ajoutés proches d'items retirés ; --rattacher NOUVEAU=ANCIEN garde les cases :")
        for x in r.ressemblances:
            print(f"  {x['nouveau']['code']}={' ou '.join(o['code'] for o in x['anciens'])}")
    if r.corrections:
        print("\nCorrigé ici et différent dans le fichier ; gardé tel quel sans --ecraser :")
        for x in r.corrections:
            for champ, v in x["champs"].items():
                print(f"  {x['code']} {champ} : ici « {v['ici']} », fichier « {v['fichier']} »")


def importer(config: Config, a) -> None:
    try:
        donnees = json.loads(a.fichier.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise Invalide(f"Fichier illisible : {e}") from None
    liens = {}
    for r in a.rattacher:
        nouveau, separateur, ancien = r.partition("=")
        if not separateur:
            raise Invalide("--rattacher attend NOUVEAU=ANCIEN.")
        liens[nouveau] = ancien
    arguments = {"rattachements": liens, "ecraser": a.ecraser}
    if a.appliquer:
        with base.ecriture(a.moteur) as c:
            programme = _programme(c, a.programme)
            _afficher(importation.appliquer(c, SYSTEME, programme, donnees, a.appliquer, **arguments))
        print("\nImport appliqué.")
        return
    with base.lecture(a.moteur) as c:
        r = importation.simuler(c, SYSTEME, _programme(c, a.programme), donnees, **arguments)
    _afficher(r)
    if r.vide:
        print("\nRien à changer.")
    else:
        print(f"\nSimulation, rien n'est écrit. Pour appliquer : ajoutez --appliquer {r.empreinte}")


def creer_admin(config: Config, a) -> None:
    mot_de_passe = _mot_de_passe()
    with base.ecriture(a.moteur) as c:
        comptes.creer_admin(c, SYSTEME, a.email, a.nom, mot_de_passe, _programme(c, a.programme))
    print("Compte créé.")


def inviter(config: Config, a) -> None:
    with base.ecriture(a.moteur) as c:
        jeton = comptes.inviter(c, SYSTEME, a.email, _programme(c, a.programme), a.role)
    print(f"À transmettre à cette personne, valable 7 jours :\n{config.lien(jeton)}")


def nouveau_mot_de_passe(config: Config, a) -> None:
    with base.ecriture(a.moteur) as c:
        jeton = comptes.lien_mot_de_passe(c, SYSTEME, a.email)
    print(f"À transmettre à cette personne, valable 24 heures :\n{config.lien(jeton)}")


def supprimer_compte(config: Config, a) -> None:
    if input(f"Effacer définitivement {a.email} et son avancement ? Tapez oui : ") != "oui":
        raise Invalide("Rien n'a été effacé.")
    with base.ecriture(a.moteur) as c:
        comptes.supprimer(c, SYSTEME, a.email, config.supprimes)
    print("Compte supprimé.")


def sauvegarder(config: Config, _) -> None:
    print(sauvegarde.sauvegarder(config))


def envoyer_sauvegarde(config: Config, a) -> None:
    nom, taille = envoi.envoyer(config, a.cles)
    print(f"Envoyée : {nom} ({taille} octets)")


def noter_copie(config: Config, _) -> None:
    print(f"Copie notée : {sauvegarde.noter_copie(config):%Y-%m-%d %H:%M} UTC")


def noter_echec(config: Config, a) -> None:
    miseajour.noter_echec(config, a.version_en_echec)
    print("Échec noté." if a.version_en_echec else "Plus aucun échec noté.")


def restaurer(config: Config, a) -> None:
    ancienne = sauvegarde.restaurer(config, a.fichier, a.remplacer)
    print("Base restaurée." + (f" Copie de l'ancienne : {ancienne}" if ancienne else ""))


def _arguments() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="tourniquet", description="Suivi des révisions de médecine.")
    p.add_argument("--version", action="version", version=__version__)
    commandes = p.add_subparsers(required=True, metavar="commande")

    def commande(nom, action, aide, base_requise=True):
        s = commandes.add_parser(nom, help=aide)
        s.set_defaults(action=action, base_requise=base_requise)
        return s

    commande("mettre-a-jour", mettre_a_jour, "crée la base ou l'amène à la version du code", False)
    s = commande("servir", servir, "lance le site", False)
    s.add_argument("--hote", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8000)
    s = commande("creer-programme", creer_programme, "crée un programme vide")
    s.add_argument("faculte")
    s.add_argument("nom")
    commande("programmes", lister_programmes, "liste les programmes")
    s = commande("importer", importer, "simule puis applique l'import d'un programme")
    s.add_argument("fichier", type=Path)
    s.add_argument("--programme")
    s.add_argument("--rattacher", action="append", default=[], metavar="NOUVEAU=ANCIEN")
    s.add_argument("--ecraser", action="store_true", help="le fichier l'emporte sur les corrections")
    s.add_argument("--appliquer", metavar="EMPREINTE")
    s = commande("creer-admin", creer_admin, "crée un compte d'administration")
    s.add_argument("email")
    s.add_argument("nom")
    s.add_argument("--programme")
    s = commande("inviter", inviter, "crée un lien d'invitation")
    s.add_argument("email")
    s.add_argument("--programme")
    s.add_argument("--role", choices=["membre", "admin"], default="membre")
    s = commande("mot-de-passe", nouveau_mot_de_passe, "crée un lien pour choisir un nouveau mot de passe")
    s.add_argument("email")
    s = commande("supprimer-compte", supprimer_compte, "efface un compte et son avancement")
    s.add_argument("email")
    commande("sauvegarder", sauvegarder, "copie la base et contrôle la copie", False)
    s = commande(
        "envoyer-sauvegarde", envoyer_sauvegarde, "chiffre une copie de la base et l'envoie ailleurs", False
    )
    s.add_argument("cles", type=Path, help="fichier de clés publiques age")
    commande("noter-copie", noter_copie, "note qu'une sauvegarde vient d'être rangée ailleurs", False)
    s = commande("noter-echec", noter_echec, "note qu'une mise à jour automatique a échoué", False)
    s.add_argument("version_en_echec", nargs="?", metavar="VERSION", help="absente : efface l'alerte")
    s = commande("restaurer", restaurer, "remplace la base par une sauvegarde", False)
    s.add_argument("fichier", type=Path)
    s.add_argument("--remplacer", action="store_true", help="accepte de remplacer une base existante")
    return p


def principal(argv: list[str] | None = None) -> int:
    a = _arguments().parse_args(argv)
    config = lire_config()
    try:
        if a.base_requise:
            a.moteur = base.creer_moteur(config.url_base)
            if base.version_actuelle(a.moteur) != base.version_attendue():
                raise Invalide("La base n'est pas à jour. Lancez : tourniquet mettre-a-jour")
        a.action(config, a)
    except (Erreur, RuntimeError) as e:
        print(f"Erreur : {e}", file=sys.stderr)
        return 1
    finally:
        if getattr(a, "moteur", None):
            a.moteur.dispose()
    return 0
