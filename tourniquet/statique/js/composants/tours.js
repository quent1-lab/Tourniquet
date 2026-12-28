// Choix d'un nombre de tours déjà faits et d'une maîtrise, pour plusieurs items à la fois.
import { $, el, remplir } from '../dom.js';
import { R } from '../suivi.js';

/** Tours voulus par étape : n partout, sans dépasser le nombre de chacune. `regle` : celle des items, ou des SDD. */
export const partout = (n, regle = R) => Object.fromEntries(regle.etapes.map(e => [e.cle, Math.min(n, e.passages)]));
export const indique = vise => Object.values(vise).some(n => n > 0);

/** Le nombre commun à plusieurs choix, ou rien s'ils diffèrent. */
export function commun(choix, regle = R) {
  const n = Math.max(...choix.flatMap(Object.values));
  const voulu = partout(n, regle);
  return choix.every(vise => regle.etapes.every(e => vise[e.cle] === voulu[e.cle])) ? n : null;
}

export function choixTours(valeur, { depuis = 0, max = R.passages, nom, choisir }) {
  return el('span', { class: 'tr', role: 'group', 'aria-label': `Tours déjà faits, ${nom}` },
    Array.from({ length: max - depuis + 1 }, (_, k) => k + depuis).map(n =>
      el('button', { type: 'button', 'data-c': `${nom}|${n}`, 'aria-pressed': String(valeur === n), onclick: () => choisir(n) }, n)));
}

export function choixNiveau(valeur, nom, choisir) {
  return el('div', { class: 'dl fac' }, el('span', {}, 'Maîtrise, si tu veux'),
    el('span', { class: 'nivs', role: 'group', 'aria-label': `Maîtrise, ${nom}` }, R.niveaux.map(n =>
      el('button', { type: 'button', 'data-c': `${nom}|${n.cle}`, variables: { '--n': n.couleur }, 'aria-pressed': String(valeur === n.cle),
        onclick: () => choisir(valeur === n.cle ? null : n.cle) }, n.nom))));
}

export const lien = (texte, cle, onclick, attributs = {}) =>
  el('button', { type: 'button', class: 'lien', 'data-c': cle, onclick, ...attributs }, texte);

/** Refait un contenu sans faire perdre sa place à qui navigue au clavier. */
export function refaire(parent, ...contenu) {
  const cle = parent.contains(document.activeElement) && document.activeElement.dataset.c;
  remplir(parent, ...contenu);
  if (cle) $(`[data-c="${CSS.escape(cle)}"]`, parent)?.focus({ preventScroll: true });
}
