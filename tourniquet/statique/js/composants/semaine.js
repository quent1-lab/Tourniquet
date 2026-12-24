// « Cette semaine » : l'objectif, un carré par item, et ce qui suit.
import { el } from '../dom.js';
import { bilan, dire, ecart, periodeDe, plus, semaineDe } from '../objectifs.js';
import { aujourdhui, court, planning, pluriel } from '../suivi.js';
import { couleur } from './module.js';

const CARRES = 60; // au-delà, une barre se lit mieux

export const nomType = cle => planning.types.find(t => t.cle === cle)?.nom ?? cle;
export const joursAvant = partiel => pluriel(ecart(aujourdhui(), partiel.jour), 'jour');

function mots(b) {
  if (!b.partiel) return ['Pas d’objectif', 'Ajoute la date d’un partiel pour savoir quoi faire chaque semaine.'];
  if (!b.but) return b.faits ? ['En avance', `${pluriel(b.faits, 'item')} cette semaine, sans rien de prévu.`] : ['Semaine libre', 'Rien de prévu cette semaine.'];
  const reste = b.but - b.faits;
  if (reste <= 0) return ['Semaine bouclée', reste ? `${pluriel(-reste, 'item')} d’avance, la suite s’allège.` : b.but > 1 ? `Les ${b.but} items sont faits.` : 'L’item prévu est fait.'];
  if (b.faits * 2 >= b.but) return [reste === 1 ? 'Plus qu’un item' : `Plus que ${reste} items`, `sur les ${b.but} de la semaine.`];
  return b.faits ? [`${pluriel(b.faits, 'item')} sur ${b.but}`, `Encore ${reste} avant dimanche soir.`]
    : [`${pluriel(b.but, 'item')} à boucler`, 'avant dimanche soir.'];
}

function carres(b) {
  const longueur = x => Math.max(x.but, x.faits);
  const total = b.parts.reduce((s, x) => s + longueur(x), 0);
  if (!total) return null;
  return el('div', { class: `carres${total > CARRES ? ' barre' : ''}`, role: 'img', 'aria-label': `${b.faits} sur ${b.but}` },
    total > CARRES
      ? b.parts.map(x => el('span', { class: 'fil pm', ...couleur(x.m, { flex: longueur(x), '--v': x.faits / longueur(x) }) }))
      : b.parts.flatMap(x => Array.from({ length: longueur(x) }, (_, k) => el('i', { class: `pm${k < x.faits ? ' ok' : ''}`, ...couleur(x.m) }))));
}

function suite({ suite: s }) {
  if (!s) return '';
  const periodes = new Set(semaineDe(s.lundi).map(periodeDe).filter(Boolean).map(p => nomType(p.type).toLowerCase()));
  return `Semaine prochaine : ${s.total ? pluriel(s.total, 'item') : 'rien de prévu'}${periodes.size ? `, ${[...periodes].join(' et ')}` : ''}`;
}

export function carteSemaine() {
  const b = bilan();
  const [titre, texte] = mots(b);
  return el('section', { class: 'semaine' },
    el('div', { class: 'titre' }, el('h2', {}, 'Cette semaine'),
      el('a', { class: 'lien', href: '#planning' }, b.partiel ? `${b.partiel.nom} dans ${joursAvant(b.partiel)}` : 'Ajouter un partiel')),
    el('p', { class: 'gros', 'aria-live': 'polite' }, titre), el('p', {}, texte), carres(b),
    b.partiel && el('div', { class: 'suite' },
      el('p', { class: 'parmod' }, b.parts.map(x => el('span', { class: 'pm', ...couleur(x.m) }, el('i', { class: 'pasti' }), `${court(x.m)} : ${x.faits} sur ${x.but}`))),
      el('p', { class: 'aide' }, suite(b))));
}

export const jourCourt = jour => dire(jour, { day: 'numeric', month: 'short' });
export const jourLong = jour => dire(jour, { weekday: 'long', day: 'numeric', month: 'long' });
export const demain = () => plus(aujourdhui(), 1);
