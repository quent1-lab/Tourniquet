// « Cette semaine » : l'objectif, un carré par tour, un rond par DP, et ce qui suit.
import { el } from '../dom.js';
import { bilan, dire, ecart, periodeDe, plus, semaineDe } from '../objectifs.js';
import { aPart, aujourdhui, compterEtape, court, planning, pluriel, R } from '../suivi.js';
import { couleur } from './module.js';

const CARRES = 60; // au-delà, une barre se lit mieux

export const nomType = cle => planning.types.find(t => t.cle === cle)?.nom ?? cle;
export const joursAvant = partiel => pluriel(ecart(aujourdhui(), partiel.jour), 'jour');

/** « Tours et DP par semaine » : ce qui compte dans la charge. */
export const unites = suite => ['Tours', ...aPart(R).map(e => e.nom)].join(' et ') + ` ${suite}`;
/** « +1 ECOS », « +3 en plus » : le travail de la semaine qui ne sert pas un partiel. */
export const enPlus = b => (b.enPlus > 0 ? `+${b.enPlus} ${b.ecos === b.enPlus ? 'ECOS' : 'en plus'}` : '');

/** « 3 DP » dans une liste de tâches ; rien s'il n'y en a pas. */
const dont = taches => aPart(R).map(e => [e, taches.filter(x => !x.fait && x.etape?.cle === e.cle).length])
  .filter(([, n]) => n).map(([e, n]) => compterEtape(n, e)).join(' et ');

function mots(b) {
  if (!b.partiel) return ['Pas d’objectif', 'Ajoute la date d’un partiel pour savoir quoi faire chaque semaine.'];
  if (!b.but) return b.faits ? ['En avance', `${b.faits} ${b.faits > 1 ? 'faits' : 'fait'} cette semaine, sans rien de prévu.`] : ['Semaine libre', 'Rien de prévu cette semaine.'];
  const reste = b.but - b.faits;
  const aussi = dont(b.parts.flatMap(x => x.marques));
  const quoi = aussi && `, dont ${aussi}`;
  if (reste <= 0) return ['Semaine bouclée', reste ? `${-reste} d’avance, la suite s’allège.` : 'Tout ce qui était prévu est fait.'];
  if (b.faits * 2 >= b.but) return [reste === 1 ? 'Plus qu’un' : `Plus que ${reste}`, `sur les ${b.but} de la semaine${quoi}.`];
  return b.faits ? [`${b.faits} sur ${b.but}`, `Encore ${reste} avant dimanche soir${quoi}.`]
    : [`${b.but} à faire`, `avant dimanche soir${quoi}.`];
}

function carres(b) {
  const longueur = x => x.marques.length;
  const total = b.parts.reduce((s, x) => s + longueur(x), 0);
  if (!total) return null;
  return el('div', { class: `carres${total > CARRES ? ' barre' : ''}`, role: 'img', 'aria-label': `${b.faits} sur ${b.but}` },
    total > CARRES
      ? b.parts.map(x => el('span', { class: 'fil pm', ...couleur(x.m, { flex: longueur(x), '--v': x.faits / longueur(x) }) }))
      : b.parts.flatMap(x => x.marques.map(t => el('i', { class: `pm${t.fait ? ' ok' : ''}${t.etape ? ' dp' : ''}`, ...couleur(x.m) }))));
}

function suite({ suite: s }) {
  if (!s) return '';
  const aussi = dont([...s.taches.values()].flat());
  const periodes = new Set(semaineDe(s.lundi).map(periodeDe).filter(Boolean).map(p => nomType(p.type).toLowerCase()));
  return `Semaine prochaine : ${s.total ? `${s.total} à faire${aussi && `, dont ${aussi}`}` : 'rien de prévu'}${periodes.size ? `, ${[...periodes].join(' et ')}` : ''}`;
}

export function carteSemaine() {
  const b = bilan();
  const [titre, texte] = mots(b);
  return el('section', { class: 'semaine' },
    el('div', { class: 'titre' }, el('h2', {}, 'Cette semaine'),
      el('a', { class: 'lien', href: '#planning' }, b.partiel ? `${b.partiel.nom} dans ${joursAvant(b.partiel)}` : 'Ajouter un partiel')),
    el('p', { class: 'gros', 'aria-live': 'polite' }, titre), el('p', {}, texte, b.but > 0 && enPlus(b) && ` ${enPlus(b)}.`), carres(b),
    b.partiel && el('div', { class: 'suite' },
      el('p', { class: 'parmod' }, b.parts.map(x => el('span', { class: 'pm', ...couleur(x.m) }, el('i', { class: 'pasti' }), `${court(x.m)} : ${x.faits} sur ${x.but}`))),
      el('p', { class: 'aide' }, suite(b))));
}

export const jourCourt = jour => dire(jour, { day: 'numeric', month: 'short' });
export const jourLong = jour => dire(jour, { weekday: 'long', day: 'numeric', month: 'long' });
export const demain = () => plus(aujourdhui(), 1);
