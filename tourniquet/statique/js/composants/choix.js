// Choisir des items dans tout le programme : ceux déjà cochés restent en tête, la recherche apporte les autres.
import { el, remplir } from '../dom.js';
import { moduleCourant } from '../objectifs.js';
import { college, correspond, item, modules, pluriel, R, tours } from '../suivi.js';
import { couleur } from './module.js';

const TROUVES = 40;

export const itemsChoisis = dans => new FormData(dans.matches('form') ? dans : dans.querySelector('form')).getAll('ligne');

export function choixItems(lignes) {
  const pris = new Set(lignes);
  const compte = el('span', { class: 'aide', 'aria-live': 'polite' });
  const liste = el('div', { class: 'choix', role: 'group', 'aria-label': 'Items' });
  const compter = () => { compte.textContent = pris.size ? pluriel(pris.size, 'choisi') : ''; };
  const ligne = i => el('label', { class: 'pm', ...couleur(i.module) },
    el('input', { type: 'checkbox', name: 'ligne', value: i.id, checked: pris.has(i.id), onchange(e) {
      pris[e.target.checked ? 'add' : 'delete'](i.id);
      compter();
    } }), el('span', { class: 'pas' }, i.numero ?? '?'), el('span', {}, i.libelle, el('small', {}, college(i))));
  function lister(recherche) {
    const choisis = [...pris].map(item).filter(Boolean);
    const trouves = (recherche.trim() ? modules.flatMap(m => m.items).filter(i => correspond(i, recherche)) : moduleCourant()?.items ?? [])
      .filter(i => !pris.has(i.id) && tours(i) < R.passages); // un item terminé n'a plus rien à valider
    remplir(liste, choisis.map(ligne), trouves.slice(0, TROUVES).map(ligne),
      !trouves.length && el('p', { class: 'aide' }, 'Aucun autre item ne correspond.'),
      trouves.length > TROUVES && el('p', { class: 'aide' }, 'Précise la recherche pour voir la suite.'));
    liste.scrollTop = 0;
  }
  lister('');
  compter();
  return el('div', { class: 'items' }, el('div', { class: 'titre' }, el('h3', {}, 'Items'), compte),
    el('input', { class: 'cherche', type: 'search', placeholder: 'Numéro, mot, collège', 'aria-label': 'Rechercher un item',
      oninput: e => lister(e.target.value), onkeydown: e => e.key === 'Enter' && e.preventDefault() }), liste);
}
