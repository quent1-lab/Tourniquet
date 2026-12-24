// Fenêtres du planning : ajouter ou modifier un partiel ou une période, voir un jour, régler son rythme.
import { ajouterAuPlanning, modifierAuPlanning, reglerRythmes, remettreAuPlanning, retirerDuPlanning } from '../actions.js';
import { $, champ, el, formulaire, icone, remplir } from '../dom.js';
import { faitsParJour, plus, rythme, semestreCourant, vises } from '../objectifs.js';
import { aujourdhui, court, modules, planning, pluriel, R, semestres } from '../suivi.js';
import { changer, fermerBarre } from './barre.js';
import { couleur } from './module.js';
import { demain, jourLong, nomType } from './semaine.js';

const volet = $('dialog');
const DUREE = 6; // jours proposés après le premier, pour une période
const PARTIEL = 'partiel';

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

const typesPossibles = () => [{ cle: PARTIEL, nom: 'Partiel' }, ...planning.types];
const choixType = (courant, types, choisir) => el('div', { class: 'types' }, types.map(t =>
  el('button', { type: 'button', class: `ty ${t.cle}`, 'aria-pressed': courant && String(t.cle === courant), onclick: () => choisir(t.cle) }, el('i'), t.nom)));

const corpsPartiel = p => ({ nom: p.nom, jour: p.jour, modules: p.modules });
const corpsPeriode = p => ({ type: p.type, debut: p.debut, fin: p.fin, rythme: p.rythme });

/** Enregistre un ajout ou un changement, avec de quoi l'annuler. */
async function garder(genre, corps, avant, nom) {
  if (avant) {
    const ancien = genre === 'partiels' ? corpsPartiel(avant) : corpsPeriode(avant);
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
    el('div', { class: 'visees' }, el('h3', {}, 'Tours visés'), el('p', { class: 'aide' }, 'Les tours déjà faits comptent.'), proches.map(ligne),
      autres.length > 0 && el('details', {}, el('summary', {}, 'Autres modules'), autres.map(([s, l]) => [el('p', { class: 'aide' }, s.nom), ...l.map(ligne)]).flat())),
  ];
}

const nomRythme = r => (r.items ? `${r.nom}, ${r.items}` : r.nom);
const champsPeriode = p => [
  el('div', { class: 'duo' }, champ('debut', 'Du', { type: 'date', value: p.debut }), champ('fin', 'Au', { type: 'date', value: p.fin })),
  el('div', { class: 'rythmes' }, el('h3', {}, 'Rythme'), radios('rythme', 'Rythme', planning.rythmes.map(r => [r.cle, nomRythme(r)]), p.rythme),
    el('p', { class: 'aide' }, 'En items par semaine, au plus.')),
];

/** `x` : un partiel ou une période à modifier. Sans `id`, c'est un ajout ; sans `type`, il se choisit d'abord. */
export function ouvrirElement(type, x = {}, { ajoute = () => {} } = {}) {
  const neuf = !x.id;
  const titre = neuf ? 'Ajouter au planning' : type === PARTIEL ? 'Partiel' : nomType(type);
  const types = neuf ? typesPossibles() : type === PARTIEL ? [] : planning.types;
  const premier = x.jour ?? x.debut ?? demain();
  // Changer de type garde les dates déjà saisies.
  const changerType = cle => {
    const saisi = $('form', volet) ? Object.fromEntries(new FormData($('form', volet))) : {};
    const debut = saisi.debut || saisi.jour || premier;
    const fin = saisi.fin || x.fin || plus(debut, DUREE);
    ouvrirElement(cle, { id: x.id, avant: x.avant ?? (x.id ? x : null), nom: saisi.nom, jour: debut, debut, fin: fin < debut ? plus(debut, DUREE) : fin }, { ajoute });
  };
  const choix = types.length > 0 && choixType(type, types, changerType);
  if (!type) return ouvrir(titre, el('p', { class: 'aide' }, 'Que veux-tu ajouter ?'), choix);
  const avant = x.avant ?? (neuf ? null : x);
  const partiel = type === PARTIEL;
  const valeurs = partiel ? { id: x.id, nom: x.nom || 'Partiels', jour: x.jour > aujourdhui() || !neuf ? x.jour : demain(), modules: x.modules ?? {} }
    : { ...x, debut: premier, fin: x.fin ?? plus(premier, DUREE), rythme: x.rythme ?? planning.types.find(t => t.cle === type).rythme };
  const form = formulaire({
    champs: partiel ? champsPartiel(valeurs) : champsPeriode(valeurs),
    bouton: neuf ? 'Ajouter' : 'Enregistrer',
    async envoyer(v) {
      const corps = partiel ? { nom: v.nom, jour: v.jour, modules: Object.fromEntries(modules.map(m => [m.id, Number(v[`m-${m.id}`] ?? 0)]).filter(([, n]) => n)) }
        : { type, debut: v.debut, fin: v.fin, rythme: v.rythme };
      await garder(partiel ? 'partiels' : 'periodes', corps, avant, partiel ? v.nom : nomType(type));
      if (neuf) ajoute(corps.jour ?? corps.debut);
    },
  });
  if (!neuf) form.append(boutonRetirer(partiel ? 'partiels' : 'periodes', x, partiel ? x.nom : nomType(type)));
  return ouvrir(titre, choix, form);
}

/** Ce qui est fait et prévu un jour donné, et de quoi ajouter à partir de lui. */
export function ouvrirJour(jour, prevus, options) {
  const partiels = planning.partiels.filter(p => p.jour === jour);
  const faits = faitsParJour()[jour] ?? [];
  if (partiels.length === 1 && !faits.length) return ouvrirElement(PARTIEL, partiels[0], options);
  const types = typesPossibles().filter(t => t.cle !== PARTIEL || jour > aujourdhui());
  return ouvrir(jourLong(jour),
    partiels.map(p => el('button', { type: 'button', class: 'ty partiel', onclick: () => ouvrirElement(PARTIEL, p, options) }, el('i'), p.nom)),
    faits.length > 0 && el('div', {}, el('h3', {}, `${pluriel(faits.length, 'item')} ${faits.length > 1 ? 'faits' : 'fait'}`),
      el('ul', { class: 'dujour' }, faits.map(({ item, tour }) => el('li', { class: 'pm', ...couleur(item.module) },
        el('span', { class: 'pas' }, court(item.module)), el('span', {}, item.libelle, el('small', {}, `Tour ${tour}`)))))),
    prevus > 0 ? el('p', {}, `Environ ${pluriel(prevus, 'item')}${jour === aujourdhui() ? ' encore' : ''}, ceux que tu veux.`)
      : !faits.length && !partiels.length && el('p', { class: 'aide' }, 'Rien ce jour-là.'),
    el('div', {}, el('h3', {}, 'Ajouter à partir de ce jour'),
      choixType(null, types, cle => ouvrirElement(cle, { jour, debut: jour, fin: plus(jour, DUREE) }, options))));
}

export function ouvrirRythme() {
  const reglables = planning.rythmes.filter(r => r.items);
  const avant = Object.fromEntries(reglables.map(r => [r.cle, r.items]));
  ouvrir('Mon rythme', el('p', { class: 'aide' }, 'Combien d’items par semaine, au plus ?'), formulaire({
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
