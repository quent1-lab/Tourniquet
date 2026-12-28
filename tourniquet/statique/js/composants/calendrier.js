// Fenêtres du planning : ajouter ou modifier un partiel ou une période, voir un jour, régler son rythme.
import { ajouterAuPlanning, modifierAuPlanning, reglerRythmes, remettreAuPlanning, retirerDuPlanning } from '../actions.js';
import { $, champ, el, formulaire, icone, remplir } from '../dom.js';
import { etapesDe, faitsParJour, plus, prevuFait, rythme, seancesDu, semestreCourant, vises } from '../objectifs.js';
import { aPart, aujourdhui, court, duTour, fait, modules, planning, pluriel, R, semestres } from '../suivi.js';
import { changer, fermerBarre } from './barre.js';
import { choixItems, itemsChoisis } from './choix.js';
import { couleur } from './module.js';
import { demain, jourLong, nomType, unites } from './semaine.js';

const volet = $('dialog');
const DUREE = 6; // jours proposés après le premier, pour une période
const PARTIEL = 'partiel';
const SEANCE = 'seance';
const ECOS = 'ecos';
const GENRES = { [PARTIEL]: 'partiels', [SEANCE]: 'seances', [ECOS]: 'ecos' };
const genreDe = type => GENRES[type] ?? 'periodes';

function ouvrir(titre, ...contenu) {
  volet.className = 'pop';
  volet.setAttribute('aria-label', titre);
  remplir(volet, el('div', { class: 'det' },
    el('header', {}, el('h2', {}, titre), el('button', { type: 'button', class: 'fermer', 'aria-label': 'Fermer', onclick: () => volet.close() }, icone('croix'))),
    contenu));
  fermerBarre();
  if (!volet.open) {
    volet.showModal();
    history.pushState({ volet: true }, '');
  }
  volet.scrollTop = 0;
}

/** Une ligne de choix dont un seul vaut. */
const radios = (nom, etiquette, choix, valeur) => el('div', { class: 'radios', role: 'radiogroup', 'aria-label': etiquette }, choix.map(([cle, texte]) =>
  el('label', {}, el('input', { type: 'radio', name: nom, value: cle, checked: String(cle) === String(valeur) }), el('span', {}, texte))));

const typesPossibles = () => [{ cle: SEANCE, nom: 'Séance' }, { cle: PARTIEL, nom: 'Partiel' }, { cle: ECOS, nom: 'Jour des ECOS' }, ...planning.types];
const choixType = (courant, types, choisir) => el('div', { class: 'types' }, types.map(t =>
  el('button', { type: 'button', class: `ty ${t.cle}`, 'aria-pressed': courant && String(t.cle === courant), onclick: () => choisir(t.cle) }, el('i'), t.nom)));

export const corpsPartiel = p => ({ nom: p.nom, jour: p.jour, debut: p.debut, modules: p.modules });
const corpsPeriode = p => ({ type: p.type, debut: p.debut, fin: p.fin, rythme: p.rythme });

const corpsSeance = s => ({ titre: s.titre, jour: s.jour, etapes: s.etapes, lignes: s.lignes });
const CORPS = { partiels: corpsPartiel, periodes: corpsPeriode, seances: corpsSeance, ecos: e => ({ jour: e.jour }) };

/** Enregistre un ajout ou un changement, avec de quoi l'annuler. */
async function garder(genre, corps, avant, nom) {
  if (avant) {
    const ancien = CORPS[genre](avant);
    await changer(() => modifierAuPlanning(genre, avant.id, corps), `${nom} : modifié`, () => modifierAuPlanning(genre, avant.id, ancien));
  } else {
    let id;
    await changer(async () => { id = await ajouterAuPlanning(genre, corps); }, `${nom} : ajouté`, () => retirerDuPlanning(genre, id));
  }
  volet.close();
}

function boutonRetirer(genre, x, nom) {
  return el('button', { type: 'button', class: 'second', async onclick(e) {
    e.target.disabled = true;
    try {
      await changer(() => retirerDuPlanning(genre, x.id), `${nom} : retiré`, () => remettreAuPlanning(genre, x.id));
      volet.close();
    } catch (erreur) {
      e.target.disabled = false;
      $('.message', volet).textContent = erreur.message;
    }
  } }, 'Retirer');
}

function champsPartiel(p) {
  const courant = semestreCourant();
  const choix = [[0, 'Non'], ...Array.from({ length: R.passages }, (_, n) => [n + 1, n + 1])];
  const ligne = m => el('div', { class: 'viser' }, el('span', {}, m.nom), radios(`m-${m.id}`, `Tours visés, ${m.nom}`, choix, vises(m, p)));
  const remplis = modules.filter(m => m.items.length);
  const proches = remplis.filter(m => m.semestre === courant || p.modules[m.id]);
  const autres = semestres.map(s => [s, remplis.filter(m => m.semestre === s && !proches.includes(m))]).filter(([, l]) => l.length);
  return [
    el('div', { class: 'duo' }, champ('nom', 'Nom', { maxlength: 60, value: p.nom }),
      champ('jour', 'Date', { type: 'date', value: p.jour, min: p.id ? null : demain() })),
    champ('debut', 'Début des révisions, si tu veux le choisir', { type: 'date', value: p.debut, required: false },
      'Sans date : après le partiel d’un autre semestre, sinon dès maintenant.'),
    el('div', { class: 'visees' }, el('h3', {}, 'Tours visés'), el('p', { class: 'aide' }, `Les tours déjà faits comptent.${aPart(R).length ? ` Les ${aPart(R).map(e => e.nom).join(' et ')} suivent ton profil.` : ''}`), proches.map(ligne),
      autres.length > 0 && el('details', {}, el('summary', {}, 'Autres modules'), autres.map(([s, l]) => [el('p', { class: 'aide' }, s.nom), ...l.map(ligne)]).flat())),
  ];
}

/** Une ou plusieurs étapes. Aucune, ou celles du tour : le tour entier. */
function choixEtapes(prevues) {
  const cocher = tout => boite.querySelectorAll('input').forEach(x => { x.checked = !x.value === tout; });
  const case_ = (cle, nom, coche) => el('label', {}, el('input', { type: 'checkbox', name: 'etape', value: cle, checked: coche, onchange() {
    const choisies = etapesChoisies(boite);
    if (!cle || !choisies.length || choisies.join() === duTour(R).map(e => e.cle).join()) cocher(true);
    else $('input[value=""]', boite).checked = false;
  } }), el('span', {}, nom));
  const boite = el('div', { class: 'radios', role: 'group', 'aria-label': 'À faire' },
    case_('', 'Tour entier', !prevues.length), R.etapes.map(e => case_(e.cle, e.nom, prevues.includes(e.cle))));
  return boite;
}
const etapesChoisies = dans => [...dans.querySelectorAll('[name=etape]:checked')].map(x => x.value).filter(Boolean);

const champsSeance = s => [
  el('div', { class: 'duo' }, champ('titre', 'Titre', { maxlength: 60, value: s.titre }), champ('jour', 'Date', { type: 'date', value: s.jour })),
  el('div', { class: 'etapes' }, choixEtapes(s.etapes)),
  choixItems(s.lignes),
];

const champsEcos = e => [
  champ('jour', 'Date', { type: 'date', value: e.jour, min: e.id ? null : demain() }),
  el('p', { class: 'aide' }, 'Il s’affiche au calendrier. Tes objectifs et ton rythme d’items ne changent pas.'),
];

const nomRythme = r => (r.items ? `${r.nom}, ${r.items}` : r.nom);
const champsPeriode = p => [
  el('div', { class: 'duo' }, champ('debut', 'Du', { type: 'date', value: p.debut }), champ('fin', 'Au', { type: 'date', value: p.fin })),
  el('div', { class: 'rythmes' }, el('h3', {}, 'Rythme'), radios('rythme', 'Rythme', planning.rythmes.map(r => [r.cle, nomRythme(r)]), p.rythme),
    el('p', { class: 'aide' }, 'En items par semaine, au plus.')),
];

/** `x` : un élément à modifier. Sans `id`, c'est un ajout ; sans `type`, il se choisit d'abord. */
const NOMS = { [PARTIEL]: 'Partiel', [SEANCE]: 'Séance', [ECOS]: 'Jour des ECOS' };
export function ouvrirElement(type, x = {}, { ajoute = () => {} } = {}) {
  const neuf = !x.id;
  const titre = neuf ? 'Ajouter au planning' : NOMS[type] ?? nomType(type);
  const types = neuf ? typesPossibles() : NOMS[type] ? [] : planning.types;
  const premier = x.jour ?? x.debut ?? (type === SEANCE ? aujourdhui() : demain());
  // Changer de type garde les dates déjà saisies.
  const changerType = cle => {
    const saisi = $('form', volet) ? Object.fromEntries(new FormData($('form', volet))) : {};
    const debut = saisi.debut || saisi.jour || (x.jour ?? x.debut); // sans date choisie, chaque type propose la sienne
    const fin = saisi.fin || x.fin || (debut && plus(debut, DUREE));
    ouvrirElement(cle, { id: x.id, avant: x.avant ?? (x.id ? x : null), nom: saisi.nom, titre: saisi.titre, ...(saisi.titre === undefined ? { etapes: x.etapes, lignes: x.lignes } : { etapes: etapesChoisies(volet), lignes: itemsChoisis(volet) }), jour: debut, debut, fin: fin < debut ? plus(debut, DUREE) : fin }, { ajoute });
  };
  const choix = types.length > 0 && choixType(type, types, changerType);
  if (!type) return ouvrir(titre, el('p', { class: 'aide' }, 'Que veux-tu ajouter ?'), choix);
  const avant = x.avant ?? (neuf ? null : x);
  const partiel = type === PARTIEL;
  const seance = type === SEANCE;
  const ecos = type === ECOS;
  const valeurs = ecos ? { id: x.id, jour: x.jour > aujourdhui() || !neuf ? x.jour : demain() } : seance ? { ...x, titre: x.titre || 'Révision', jour: premier, etapes: x.etapes ?? [], lignes: x.lignes ?? [] } : partiel ? { id: x.id, nom: x.nom || 'Partiels', jour: x.jour > aujourdhui() || !neuf ? x.jour : demain(), debut: type === x.type || !neuf ? x.debut : null, modules: x.modules ?? {} }
    : { ...x, debut: premier, fin: x.fin ?? plus(premier, DUREE), rythme: x.rythme ?? planning.types.find(t => t.cle === type).rythme };
  const form = formulaire({
    champs: ecos ? champsEcos(valeurs) : seance ? champsSeance(valeurs) : partiel ? champsPartiel(valeurs) : champsPeriode(valeurs),
    bouton: neuf ? 'Ajouter' : 'Enregistrer',
    async envoyer(v, saisie) {
      const corps = ecos ? { jour: v.jour } : seance ? { titre: v.titre, jour: v.jour, etapes: etapesChoisies(saisie), lignes: itemsChoisis(saisie) } : partiel ? { nom: v.nom, jour: v.jour, debut: v.debut || null, modules: Object.fromEntries(modules.map(m => [m.id, Number(v[`m-${m.id}`] ?? 0)]).filter(([, n]) => n)) }
        : { type, debut: v.debut, fin: v.fin, rythme: v.rythme };
      await garder(genreDe(type), corps, avant, v.titre ?? v.nom ?? NOMS[type] ?? nomType(type));
      if (neuf) ajoute(corps.jour ?? corps.debut);
    },
  });
  if (!neuf) form.append(boutonRetirer(genreDe(type), avant, avant.titre ?? avant.nom ?? NOMS[type] ?? nomType(type)));
  return ouvrir(titre, choix, form);
}

export const nomsEtapes = s => (etapesDe(s).length ? etapesDe(s).map(e => e.nom) : ['Tour entier']);
export const compteSeance = s => {
  const n = s.items.filter(i => prevuFait(s, i)).length;
  return `${n ? `${n} ${n > 1 ? 'faits' : 'fait'} sur ${s.items.length}` : pluriel(s.items.length, 'item')}`;
};

const blocSeance = (s, options) => el('div', {},
  el('div', { class: 'titre' }, el('h3', {}, s.titre), el('button', { type: 'button', class: 'lien', onclick: () => ouvrirElement(SEANCE, s, options) }, 'Modifier')),
  el('p', { class: 'aide' }, `${nomsEtapes(s).join(' et ')}, ${compteSeance(s)}`, s.par_assistant && '. Préparée avec ton assistant.'),
  el('ul', { class: 'dujour' }, s.items.map(i => el('li', { class: 'pm', ...couleur(i.module) },
    el('span', { class: 'pas' }, i.numero ?? '?'), el('span', {}, i.libelle, prevuFait(s, i) && el('small', {}, 'Fait'))))));

/** Ce qui est fait et prévu un jour donné, et de quoi ajouter à partir de lui. */
export function ouvrirJour(jour, prevus, options) {
  const partiels = planning.partiels.filter(p => p.jour === jour);
  const ecos = planning.ecos.filter(e => e.jour === jour);
  const faits = faitsParJour()[jour] ?? [];
  const seances = seancesDu(jour);
  if (partiels.length + ecos.length === 1 && !faits.length && !seances.length) {
    return partiels.length ? ouvrirElement(PARTIEL, partiels[0], options) : ouvrirElement(ECOS, ecos[0], options);
  }
  const types = typesPossibles().filter(t => ([PARTIEL, ECOS].includes(t.cle) ? jour > aujourdhui() : t.cle !== SEANCE || jour >= aujourdhui()));
  return ouvrir(jourLong(jour),
    partiels.map(p => el('button', { type: 'button', class: 'ty partiel', onclick: () => ouvrirElement(PARTIEL, p, options) }, el('i'), p.nom)),
    ecos.map(e => el('button', { type: 'button', class: 'ty ecos', onclick: () => ouvrirElement(ECOS, e, options) }, el('i'), NOMS[ECOS])),
    ...seances.map(s => blocSeance(s, options)),
    faits.length > 0 && el('div', {}, el('h3', {}, `${faits.length} ${faits.length > 1 ? 'faits' : 'fait'}`),
      el('ul', { class: 'dujour' }, faits.map(({ item, etape, n }) => el('li', { class: 'pm', ...couleur(item.module) },
        el('span', { class: 'pas' }, court(item.module)), el('span', {}, item.libelle, el('small', {}, `${item.sdd ? 'ECOS, ' : ''}${etape ? fait(etape, n) : `${item.sdd ? 'tour' : 'Tour'} ${n}`}`)))))),
    prevus > 0 ? el('p', {}, `${jour === aujourdhui() ? 'Encore environ' : 'Environ'} ${prevus} à faire, dans l’ordre que tu veux.`)
      : !faits.length && !partiels.length && !ecos.length && !seances.length && el('p', { class: 'aide' }, 'Rien ce jour-là.'),
    el('div', {}, el('h3', {}, 'Ajouter à partir de ce jour'),
      choixType(null, types, cle => ouvrirElement(cle, { jour, debut: jour, fin: plus(jour, DUREE) }, options))));
}

export function ouvrirRythme() {
  const reglables = planning.rythmes.filter(r => r.items);
  const avant = Object.fromEntries(reglables.map(r => [r.cle, r.items]));
  ouvrir('Mon rythme', el('p', { class: 'aide' }, `${unites('par semaine')}, au plus.`), formulaire({
    champs: el('div', { class: 'regler' }, reglables.map(r => el('label', {}, el('span', {}, r.nom),
      el('input', { type: 'number', name: r.cle, min: 1, max: 200, required: true, inputmode: 'numeric', value: rythme(r.cle).items })))),
    bouton: 'Enregistrer',
    async envoyer(v) {
      const items = Object.fromEntries(Object.entries(v).map(([cle, n]) => [cle, Number(n)]));
      await changer(() => reglerRythmes(items), 'Rythme enregistré', () => reglerRythmes(avant));
      volet.close();
    },
  }));
}
