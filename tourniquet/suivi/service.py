"""Suivi d'un utilisateur. Chaque requête est bornée à l'acteur : l'identifiant ne vient jamais du client."""

from collections import defaultdict
from datetime import date, timedelta

import sqlalchemy as sa

from tourniquet.acteur import Acteur
from tourniquet.base import schema as t
from tourniquet.erreurs import Conflit, Introuvable, Invalide
from tourniquet.programme import service as programmes

LIRE, ECRIRE = "suivi:lire", "suivi:ecrire"
REMARQUE_MAX, NOTE_MAX = 2000, 5000
REPENTIR = timedelta(days=1)  # une note retirée reste récupérable ce temps-là


def lire(c: sa.Connection, acteur: Acteur) -> dict:
    """Tout le suivi de l'acteur pour son programme, prêt pour l'interface."""
    acteur.exiger(LIRE)
    moi, programme = acteur.utilisateur_id, acteur.programme_id
    r, e, li = t.realisation.c, t.etape.c, t.ligne.c

    # La plus grosse lecture : dans l'ordre de la clé primaire, sans jointure ni tri.
    cles = dict(c.execute(sa.select(e.id, e.cle).where(e.programme_id == programme)).all())
    etapes: dict = defaultdict(lambda: defaultdict(list))
    for ligne_id, etape_id, fait_le in c.execute(
        sa.select(r.ligne_id, r.etape_id, r.fait_le)
        .where(r.utilisateur_id == moi)
        .order_by(r.ligne_id, r.etape_id, r.passage)
    ):
        if etape_id in cles:
            etapes[ligne_id][cles[etape_id]].append(fait_le)
    dernier = c.scalar(
        sa.select(r.ligne_id)
        .where(r.utilisateur_id == moi, r.etape_id.in_(cles))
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
        "niveaux": dict(niveaux.all()),
        "remarques": dict(remarques.all()),
        "annales": [dict(x) for x in annales.mappings()],
        "notes": _notes(c, moi),
        "dernier": dernier,
    }


# --- Items ---


def _ligne(c, acteur: Acteur, ligne_id: str) -> None:
    acteur.exiger(ECRIRE)
    li = t.ligne.c
    trouvee = c.scalar(
        sa.select(li.id).where(
            li.id == ligne_id, li.programme_id == acteur.programme_id, li.archive_le.is_(None)
        )
    )
    if not trouvee:
        raise Introuvable("Cet item n'est pas dans ton programme.")


def _etape(c, acteur: Acteur, cle: str) -> str:
    e = t.etape.c
    ident = c.scalar(sa.select(e.id).where(e.programme_id == acteur.programme_id, e.cle == cle))
    if not ident:
        raise Introuvable("Cette étape n'existe pas.")
    return ident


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
    _ligne(c, acteur, ligne_id)
    etape_id = _etape(c, acteur, etape)
    _, faits = _tours(c, acteur, ligne_id, etape_id)
    if 1 <= passage <= faits:
        return
    maximum = c.scalar(sa.select(t.programme.c.passages).where(t.programme.c.id == acteur.programme_id))
    if passage != faits + 1 or passage > maximum:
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
    _ligne(c, acteur, ligne_id)
    condition, _ = _tours(c, acteur, ligne_id, _etape(c, acteur, etape))
    fait = c.execute(
        t.realisation.update()
        .where(condition, t.realisation.c.passage == passage)
        .values(fait_le=_date(jour))
    )
    if not fait.rowcount:
        raise Introuvable("Ce tour n'est pas validé.")


def retirer(c, acteur: Acteur, ligne_id: str, etape: str, passage: int) -> None:
    """Retire le dernier tour ; sans effet s'il l'est déjà."""
    _ligne(c, acteur, ligne_id)
    condition, faits = _tours(c, acteur, ligne_id, _etape(c, acteur, etape))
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


def _texte(texte: str, maximum: int) -> str:
    texte = texte.strip().replace("\x00", "")
    if len(texte) > maximum:
        raise Invalide(f"Ce texte dépasse {maximum} caractères.")
    return texte


def remarquer(c, acteur: Acteur, ligne_id: str, texte: str) -> None:
    _ligne(c, acteur, ligne_id)
    texte = _texte(texte, REMARQUE_MAX)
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


def _marquer(c, acteur: Acteur, table: sa.Table, ident: int, retiree: bool) -> None:
    acteur.exiger(ECRIRE)
    x = table.c
    c.execute(
        table.delete().where(
            x.utilisateur_id == acteur.utilisateur_id, x.supprime_le < t.maintenant() - REPENTIR
        )
    )
    fait = c.execute(
        table.update()
        .where(x.id == ident, x.utilisateur_id == acteur.utilisateur_id)
        .values(supprime_le=t.maintenant() if retiree else None)
    )
    if not fait.rowcount and not retiree:
        raise Introuvable("Cette note n'existe plus.")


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
    r = programmes.reglages(c, acteur.programme_id)
    if annee not in r["annees"] or not 1 <= session <= r["sessions"]:
        raise Invalide("Cette session d'annales n'existe pas.")
    if not 0 <= note <= r["bareme"]:
        raise Invalide(f"La note doit être comprise entre 0 et {r['bareme']}.")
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
    _marquer(c, acteur, t.note_annale, ident, retiree)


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
    _marquer(c, acteur, t.bloc_note, ident, retiree)
