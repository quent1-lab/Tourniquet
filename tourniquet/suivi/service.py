"""Suivi d'un utilisateur. Chaque requête est bornée à l'acteur : l'identifiant ne vient jamais du client."""

import unicodedata
from collections import defaultdict
from datetime import date, timedelta

import sqlalchemy as sa

from tourniquet.acteur import Acteur
from tourniquet.base import schema as t
from tourniquet.erreurs import Conflit, Introuvable, Invalide
from tourniquet.profil import service as profil

LIRE, ECRIRE = "suivi:lire", "suivi:ecrire"
TEXTES = "textes:lire"  # remarques et bloc-notes : un accès peut lire le suivi sans eux
REMARQUE_MAX, NOTE_MAX = 2000, 5000
REPENTIR = timedelta(days=1)  # une note retirée reste récupérable ce temps-là
# Lignes par personne, bien au-delà de l'usage : un seul compte ne doit pas pouvoir remplir le disque.
PLAFONDS = {
    "bloc_note": 1000,
    "note_annale": 2000,
    "partiel": 200,
    "periode": 200,
    "seance": 1000,
    "jour_ecos": 50,
}
TEXTES_MAX = 500_000  # caractères, notes et remarques ensemble : elles se lisent d'un seul bloc
HISTORIQUE = 50  # évaluations gardées par item, les plus récentes


def lire(c: sa.Connection, acteur: Acteur) -> dict:
    """Tout le suivi de l'acteur pour son programme, prêt pour l'interface."""
    acteur.exiger(LIRE)
    moi, programme = acteur.utilisateur_id, acteur.programme_id
    r, e, li = t.realisation.c, t.etape.c, t.ligne.c

    # La plus grosse lecture : dans l'ordre de la clé primaire, sans jointure ni tri.
    connues = c.execute(sa.select(e.id, e.cle, e.type).where(e.programme_id == programme)).all()
    cles = {x.id: x.cle for x in connues}
    etapes: dict = defaultdict(lambda: defaultdict(list))
    for ligne_id, etape_id, fait_le in c.execute(
        sa.select(r.ligne_id, r.etape_id, r.fait_le)
        .where(r.utilisateur_id == moi)
        .order_by(r.ligne_id, r.etape_id, r.passage)
    ):
        if etape_id in cles:
            etapes[ligne_id][cles[etape_id]].append(fait_le)

    notes_etapes = c.execute(
        sa.select(r.ligne_id.label("ligne"), r.etape_id, r.passage, r.note, r.bareme)
        .where(r.utilisateur_id == moi, r.note.is_not(None), r.etape_id.in_(cles))
        .order_by(r.ligne_id, r.passage)
    )

    def dernier(sorte: str) -> str | None:
        siennes = [x.id for x in connues if x.type == sorte]
        return c.scalar(
            sa.select(r.ligne_id)
            .where(r.utilisateur_id == moi, r.etape_id.in_(siennes), r.lot_id.is_(None))
            .order_by(r.cree_le.desc())
            .limit(1)
        )

    m, n = t.maitrise.c, t.niveau.c
    actuelles = (
        sa.select(sa.func.max(m.id)).where(m.utilisateur_id == moi).group_by(m.ligne_id).scalar_subquery()
    )
    niveaux = c.execute(
        sa.select(m.ligne_id, n.cle)
        .join(t.niveau, n.id == m.niveau_id)
        .where(m.id.in_(actuelles), n.programme_id == programme)
    )

    q = t.remarque.c
    remarques = c.execute(
        sa.select(q.ligne_id, q.texte)
        .join(t.ligne, li.id == q.ligne_id)
        .where(q.utilisateur_id == moi, li.programme_id == programme)
    )

    a = t.note_annale.c
    annales = c.execute(
        sa.select(a.id, a.module_id.label("module"), a.annee, a.session, a.note, a.bareme)
        .join(t.module, t.module.c.id == a.module_id)
        .where(a.utilisateur_id == moi, a.supprime_le.is_(None), t.module.c.programme_id == programme)
        .order_by(a.id)
    )
    return {
        "etapes": etapes,
        "notes_etapes": [
            {
                "ligne": x.ligne,
                "etape": cles[x.etape_id],
                "passage": x.passage,
                "note": x.note,
                "bareme": x.bareme,
            }
            for x in notes_etapes
        ],
        "niveaux": dict(niveaux.all()),
        "remarques": dict(remarques.all()) if acteur.peut(TEXTES) else {},
        "annales": [dict(x) for x in annales.mappings()],
        "notes": _notes(c, moi) if acteur.peut(TEXTES) else [],
        "dernier": dernier("item"),
        "derniere_sdd": dernier("sdd"),
    }


def _effacer_retirees(c, acteur: Acteur, table: sa.Table) -> None:
    c.execute(
        table.delete().where(
            table.c.utilisateur_id == acteur.utilisateur_id,
            table.c.supprime_le < t.maintenant() - REPENTIR,
        )
    )


def verifier_place(c, acteur: Acteur, table: sa.Table) -> None:
    """À appeler avant un ajout. Ce qui est retiré depuis moins d'un jour compte encore."""
    _effacer_retirees(c, acteur, table)
    maximum = PLAFONDS[table.name]
    nombre = sa.select(sa.func.count()).where(table.c.utilisateur_id == acteur.utilisateur_id)
    if c.scalar(nombre) >= maximum:
        raise Invalide(f"Tu en as déjà {maximum} : c'est le maximum.")


# --- Items ---


def _ligne(c, acteur: Acteur, ligne_id: str) -> str:
    """Vérifie qu'un item ou une SDD est du programme ; rend lequel des deux."""
    acteur.exiger(ECRIRE)
    li = t.ligne.c
    trouvee = c.scalar(
        sa.select(li.type).where(
            li.id == ligne_id, li.programme_id == acteur.programme_id, li.archive_le.is_(None)
        )
    )
    if not trouvee:
        raise Introuvable("Cet item n'est pas dans ton programme.")
    return trouvee


def trouver_etape(c, acteur: Acteur, cle: str, sorte: str = "item") -> str:
    e = t.etape.c
    ident = c.scalar(
        sa.select(e.id).where(e.programme_id == acteur.programme_id, e.cle == cle, e.type == sorte)
    )
    if not ident:
        raise Introuvable("Cette étape n'existe pas.")
    return ident


def sans_accent(texte: str) -> str:
    return "".join(x for x in unicodedata.normalize("NFD", texte) if not unicodedata.combining(x)).lower()


def _date(jour: date | None) -> date | None:
    # Un jour de marge : l'étudiant peut être en avance sur l'heure du serveur.
    if jour and not date(2000, 1, 1) <= jour <= t.maintenant().date() + timedelta(days=1):
        raise Invalide("Cette date n'est pas possible.")
    return jour


def _tours(c, acteur: Acteur, ligne_id: str, etape_id: str):
    r = t.realisation.c
    condition = sa.and_(
        r.utilisateur_id == acteur.utilisateur_id, r.ligne_id == ligne_id, r.etape_id == etape_id
    )
    return condition, c.scalar(sa.select(sa.func.coalesce(sa.func.max(r.passage), 0)).where(condition))


def valider(c, acteur: Acteur, ligne_id: str, etape: str, passage: int, jour: date | None) -> None:
    """Valide un tour. Le refaire ne change rien : un second appareil n'écrase pas la première date."""
    etape_id = trouver_etape(c, acteur, etape, _ligne(c, acteur, ligne_id))
    _, faits = _tours(c, acteur, ligne_id, etape_id)
    if 1 <= passage <= faits:
        return
    if passage != faits + 1 or passage > profil.tours_par_etape(c, acteur)[etape]:
        raise Conflit("Ce tour ne peut pas être validé maintenant.")
    c.execute(
        t.realisation.insert().values(
            utilisateur_id=acteur.utilisateur_id,
            ligne_id=ligne_id,
            etape_id=etape_id,
            passage=passage,
            fait_le=_date(jour),
            cree_le=t.maintenant(),
        )
    )


def dater(c, acteur: Acteur, ligne_id: str, etape: str, passage: int, jour: date | None) -> None:
    sorte = _ligne(c, acteur, ligne_id)
    condition, _ = _tours(c, acteur, ligne_id, trouver_etape(c, acteur, etape, sorte))
    fait = c.execute(
        t.realisation.update()
        .where(condition, t.realisation.c.passage == passage)
        .values(fait_le=_date(jour))
    )
    if not fait.rowcount:
        raise Introuvable("Ce tour n'est pas validé.")


def noter(c, acteur: Acteur, ligne_id: str, etape: str, passage: int, note: float | None) -> None:
    """Note un tour déjà validé ; vide, elle s'efface. Elle suit le tour : le retirer l'emporte."""
    etape_id = trouver_etape(c, acteur, etape, _ligne(c, acteur, ligne_id))
    if not c.scalar(sa.select(t.etape.c.notee).where(t.etape.c.id == etape_id)):
        raise Invalide("Cette étape ne se note pas.")
    bareme = None
    if note is not None:
        bareme = profil.reglages(c, acteur)["bareme"]
        if not 0 <= note <= bareme:
            raise Invalide(f"La note doit être comprise entre 0 et {bareme}.")
        note = round(note, 2)
    condition, _ = _tours(c, acteur, ligne_id, etape_id)
    fait = c.execute(
        t.realisation.update()
        .where(condition, t.realisation.c.passage == passage)
        .values(note=note, bareme=bareme)
    )
    if not fait.rowcount:
        raise Introuvable("Ce tour n'est pas validé.")


def retirer(c, acteur: Acteur, ligne_id: str, etape: str, passage: int) -> None:
    """Retire le dernier tour ; sans effet s'il l'est déjà."""
    sorte = _ligne(c, acteur, ligne_id)
    condition, faits = _tours(c, acteur, ligne_id, trouver_etape(c, acteur, etape, sorte))
    if passage > faits:
        return
    if passage < faits:
        raise Conflit("Seul le dernier tour peut être retiré.")
    c.execute(t.realisation.delete().where(condition, t.realisation.c.passage == passage))


def evaluer(c, acteur: Acteur, ligne_id: str, niveau: str | None) -> None:
    _ligne(c, acteur, ligne_id)
    niveau_id = None
    if niveau is not None:
        n = t.niveau.c
        niveau_id = c.scalar(sa.select(n.id).where(n.programme_id == acteur.programme_id, n.cle == niveau))
        if not niveau_id:
            raise Introuvable("Ce niveau n'existe pas.")
    m = t.maitrise.c
    actuel = c.scalar(
        sa.select(m.niveau_id)
        .where(m.utilisateur_id == acteur.utilisateur_id, m.ligne_id == ligne_id)
        .order_by(m.id.desc())
        .limit(1)
    )
    if actuel != niveau_id:
        c.execute(
            t.maitrise.insert().values(
                utilisateur_id=acteur.utilisateur_id,
                ligne_id=ligne_id,
                niveau_id=niveau_id,
                le=t.maintenant(),
            )
        )
        _alleger_historique(c, acteur, [ligne_id])


def _effacer_lots_vides(c, acteur: Acteur) -> None:
    moi, lot = acteur.utilisateur_id, t.lot.c
    pleins = [
        sa.select(x.c.lot_id).where(x.c.utilisateur_id == moi, x.c.lot_id.is_not(None))
        for x in (t.realisation, t.maitrise)
    ]
    c.execute(t.lot.delete().where(lot.utilisateur_id == moi, lot.id.not_in(sa.union(*pleins))))


def _alleger_historique(c, acteur: Acteur, lignes: list[str]) -> None:
    m = t.maitrise.c
    rang = sa.func.row_number().over(partition_by=m.ligne_id, order_by=m.id.desc()).label("rang")
    evaluations = (
        sa.select(m.id, rang)
        .where(m.utilisateur_id == acteur.utilisateur_id, m.ligne_id.in_(lignes))
        .subquery()
    )
    anciennes = sa.select(evaluations.c.id).where(evaluations.c.rang > HISTORIQUE)
    c.execute(t.maitrise.delete().where(m.id.in_(anciennes)))


# --- Ajouts groupés : ce qui était fait avant le site, ou plusieurs items d'un coup ---


def completer(c, acteur: Acteur, cibles: list[dict]) -> int | None:
    """Amène des items au nombre de tours voulu, sans date et sans jamais rien retirer.

    Une cible : `items`, `etapes` (tours voulus par clé d'étape) et `niveau`, facultatif. Les tours voulus
    s'arrêtent au nombre réglé pour l'étape.
    Rend l'identifiant du lot, ou rien si tout y était déjà.
    """
    acteur.exiger(ECRIRE)
    moi, programme = acteur.utilisateur_id, acteur.programme_id
    r, m, li = t.realisation.c, t.maitrise.c, t.ligne.c
    prevus = profil.tours_par_etape(c, acteur)
    maximum = max(prevus.values())
    lignes = dict(
        c.execute(
            sa.select(li.id, li.type).where(li.programme_id == programme, li.archive_le.is_(None))
        ).all()
    )
    etapes, sortes = {}, {}
    e = t.etape.c
    for x in c.execute(sa.select(e.id, e.cle, e.type).where(e.programme_id == programme)):
        etapes[x.cle], sortes[x.cle] = x.id, x.type
    niveaux = dict(
        c.execute(sa.select(t.niveau.c.cle, t.niveau.c.id).where(t.niveau.c.programme_id == programme)).all()
    )
    faits = {
        (x.ligne_id, x.etape_id): x.tours
        for x in c.execute(
            sa.select(r.ligne_id, r.etape_id, sa.func.max(r.passage).label("tours"))
            .where(r.utilisateur_id == moi)
            .group_by(r.ligne_id, r.etape_id)
        )
    }
    actuels = dict(
        c.execute(sa.select(m.ligne_id, m.niveau_id).where(m.utilisateur_id == moi).order_by(m.id)).all()
    )
    commun = {"utilisateur_id": moi}
    maintenant = t.maintenant()
    tours, evaluations = [], []
    for cible in cibles:
        if not set(cible["items"]) <= set(lignes):
            raise Introuvable("Un de ces items n'est pas dans ton programme.")
        voulues = {sortes.get(cle) for cle in cible["etapes"]}
        if None in voulues or any({lignes[i]} != voulues for i in cible["items"] if voulues):
            raise Introuvable("Cette étape n'existe pas.")
        if any(not 0 <= n <= maximum for n in cible["etapes"].values()):
            raise Invalide(f"Le nombre de tours doit être compris entre 0 et {maximum}.")
        niveau = cible.get("niveau")
        if niveau is not None and niveau not in niveaux:
            raise Introuvable("Ce niveau n'existe pas.")
        for item in cible["items"]:
            for cle, demandes in cible["etapes"].items():
                voulus = min(demandes, prevus[cle])  # « 4 partout » s'arrête au nombre de chaque étape
                deja = faits.get((item, etapes[cle]), 0)
                for passage in range(deja + 1, voulus + 1):
                    tours.append(
                        commun
                        | {
                            "ligne_id": item,
                            "etape_id": etapes[cle],
                            "passage": passage,
                            "cree_le": maintenant,
                        }
                    )
                faits[item, etapes[cle]] = max(deja, voulus)
            if niveau is not None and actuels.get(item) != niveaux[niveau]:
                evaluations.append(
                    commun | {"ligne_id": item, "niveau_id": niveaux[niveau], "le": maintenant}
                )
                actuels[item] = niveaux[niveau]
    if not tours and not evaluations:
        return None
    ident = c.execute(t.lot.insert().values(cree_le=maintenant, **commun).returning(t.lot.c.id)).scalar_one()
    for table, valeurs in ((t.realisation, tours), (t.maitrise, evaluations)):
        if valeurs:
            c.execute(table.insert(), [v | {"lot_id": ident} for v in valeurs])
    if evaluations:
        _alleger_historique(c, acteur, [v["ligne_id"] for v in evaluations])
        _effacer_lots_vides(c, acteur)
    return ident


def defaire(c, acteur: Acteur, ident: int) -> None:
    """Retire un ajout groupé. Les tours validés un par un depuis restent, et prennent la place libérée."""
    acteur.exiger(ECRIRE)
    moi, r, m = acteur.utilisateur_id, t.realisation.c, t.maitrise.c
    if not c.scalar(sa.select(t.lot.c.id).where(t.lot.c.id == ident, t.lot.c.utilisateur_id == moi)):
        return  # déjà défait
    touches = set(
        c.execute(
            sa.select(r.ligne_id, r.etape_id).where(r.utilisateur_id == moi, r.lot_id == ident).distinct()
        ).tuples()
    )
    c.execute(t.realisation.delete().where(r.utilisateur_id == moi, r.lot_id == ident))
    c.execute(t.maitrise.delete().where(m.utilisateur_id == moi, m.lot_id == ident))
    c.execute(t.lot.delete().where(t.lot.c.id == ident))
    rang: dict = defaultdict(int)
    for x in c.execute(
        sa.select(r.ligne_id, r.etape_id, r.passage)
        .where(r.utilisateur_id == moi)
        .order_by(r.ligne_id, r.etape_id, r.passage)
    ).all():
        cle = (x.ligne_id, x.etape_id)
        rang[cle] += 1
        if cle in touches and x.passage != rang[cle]:
            c.execute(
                t.realisation.update()
                .where(
                    r.utilisateur_id == moi,
                    r.ligne_id == x.ligne_id,
                    r.etape_id == x.etape_id,
                    r.passage == x.passage,
                )
                .values(passage=rang[cle])
            )


def dernier_lot(c, acteur: Acteur) -> dict | None:
    """Le dernier ajout groupé dont il reste quelque chose."""
    acteur.exiger(LIRE)
    moi = acteur.utilisateur_id
    li = t.ligne.c
    restes = sa.union(
        *(
            sa.select(x.c.lot_id, x.c.ligne_id).where(x.c.utilisateur_id == moi, x.c.lot_id.is_not(None))
            for x in (t.realisation, t.maitrise)
        )
    ).subquery()
    r = c.execute(
        sa.select(
            t.lot.c.id,
            t.lot.c.cree_le,
            sa.func.count(sa.case((li.type == "item", li.id))).label("items"),
            sa.func.count(sa.case((li.type == "sdd", li.id))).label("sdd"),
            sa.func.count(sa.distinct(li.module_id)).label("modules"),
        )
        .join(restes, restes.c.lot_id == t.lot.c.id)
        .join(t.ligne, li.id == restes.c.ligne_id)
        .where(t.lot.c.utilisateur_id == moi, li.programme_id == acteur.programme_id)
        .group_by(t.lot.c.id, t.lot.c.cree_le)
        .order_by(t.lot.c.id.desc())
        .limit(1)
    ).mappings()
    trouve = r.first()
    return dict(trouve) if trouve else None


def _texte(texte: str, maximum: int) -> str:
    texte = texte.strip().replace("\x00", "")
    if len(texte) > maximum:
        raise Invalide(f"Ce texte dépasse {maximum} caractères.")
    return texte


def _verifier_volume(c, acteur: Acteur, texte: str, note: int | None = None, ligne: str = "") -> None:
    """Refuse un texte de trop. `note` ou `ligne` : ce qu'il remplace, et qui ne compte donc plus."""
    b, q = t.bloc_note.c, t.remarque.c
    total = len(texte)
    for colonnes, sauf in ((b, b.id != (note or 0)), (q, q.ligne_id != ligne)):
        longueur = sa.func.coalesce(sa.func.sum(sa.func.length(colonnes.texte)), 0)
        total += c.scalar(sa.select(longueur).where(colonnes.utilisateur_id == acteur.utilisateur_id, sauf))
    if total > TEXTES_MAX:
        raise Invalide("Tes notes et tes remarques prennent toute la place prévue : allège-en d'abord.")


def remarquer(c, acteur: Acteur, ligne_id: str, texte: str) -> None:
    _ligne(c, acteur, ligne_id)
    texte = _texte(texte, REMARQUE_MAX)
    if texte:
        _verifier_volume(c, acteur, texte, ligne=ligne_id)
    q = t.remarque.c
    cle = sa.and_(q.utilisateur_id == acteur.utilisateur_id, q.ligne_id == ligne_id)
    c.execute(t.remarque.delete().where(cle))
    if texte:
        c.execute(
            t.remarque.insert().values(
                utilisateur_id=acteur.utilisateur_id,
                ligne_id=ligne_id,
                texte=texte,
                modifie_le=t.maintenant(),
            )
        )


# --- Notes d'annales et bloc-notes : retirées, elles se rétablissent à leur place pendant un jour. ---


def marquer(c, acteur: Acteur, table: sa.Table, ident: int, retiree: bool, portee: str = ECRIRE) -> None:
    """Retire ou rétablit une ligne personnelle ; celles retirées depuis plus d'un jour s'effacent."""
    acteur.exiger(portee)
    x = table.c
    _effacer_retirees(c, acteur, table)
    fait = c.execute(
        table.update()
        .where(x.id == ident, x.utilisateur_id == acteur.utilisateur_id)
        .values(supprime_le=t.maintenant() if retiree else None)
    )
    if not fait.rowcount and not retiree:
        raise Introuvable("Il n'y a plus rien à rétablir.")


def noter_annale(c, acteur: Acteur, module_id: str, annee: str, session: int, note: float) -> int:
    acteur.exiger(ECRIRE)
    m = t.module.c
    connu = c.scalar(
        sa.select(m.id).where(
            m.id == module_id, m.programme_id == acteur.programme_id, m.archive_le.is_(None)
        )
    )
    if not connu:
        raise Introuvable("Ce module n'est pas dans ton programme.")
    r = profil.reglages(c, acteur)
    if annee not in r["annees"] or not 1 <= session <= r["sessions"]:
        raise Invalide("Cette session d'annales n'existe pas.")
    if not 0 <= note <= r["bareme"]:
        raise Invalide(f"La note doit être comprise entre 0 et {r['bareme']}.")
    verifier_place(c, acteur, t.note_annale)
    return c.execute(
        t.note_annale.insert()
        .values(
            utilisateur_id=acteur.utilisateur_id,
            module_id=module_id,
            annee=annee,
            session=session,
            note=round(note, 2),
            bareme=r["bareme"],
            cree_le=t.maintenant(),
        )
        .returning(t.note_annale.c.id)
    ).scalar_one()


def retirer_annale(c, acteur: Acteur, ident: int, retiree: bool = True) -> None:
    marquer(c, acteur, t.note_annale, ident, retiree)


def _notes(c, utilisateur_id: str) -> list[dict]:
    b = t.bloc_note.c
    return [
        {"id": r.id, "texte": r.texte, "cree_le": r.cree_le}
        for r in c.execute(
            sa.select(b.id, b.texte, b.cree_le)
            .where(b.utilisateur_id == utilisateur_id, b.supprime_le.is_(None))
            .order_by(b.id.desc())
        )
    ]


def ecrire_note(c, acteur: Acteur, texte: str, ident: int | None = None) -> int:
    """Ajoute une note au bloc-notes, ou remplace le texte d'une note existante."""
    acteur.exiger(ECRIRE)
    texte = _texte(texte, NOTE_MAX)
    if not texte:
        raise Invalide("La note est vide.")
    b, maintenant = t.bloc_note.c, t.maintenant()
    if ident is None:
        verifier_place(c, acteur, t.bloc_note)
    _verifier_volume(c, acteur, texte, note=ident)
    if ident is None:
        return c.execute(
            t.bloc_note.insert()
            .values(
                utilisateur_id=acteur.utilisateur_id, texte=texte, cree_le=maintenant, modifie_le=maintenant
            )
            .returning(b.id)
        ).scalar_one()
    fait = c.execute(
        t.bloc_note.update()
        .where(b.id == ident, b.utilisateur_id == acteur.utilisateur_id, b.supprime_le.is_(None))
        .values(texte=texte, modifie_le=maintenant)
    )
    if not fait.rowcount:
        raise Introuvable("Cette note n'existe plus.")
    return ident


def retirer_note(c, acteur: Acteur, ident: int, retiree: bool = True) -> None:
    marquer(c, acteur, t.bloc_note, ident, retiree)
