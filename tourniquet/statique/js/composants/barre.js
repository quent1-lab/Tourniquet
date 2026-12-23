import { $, el, remplir } from '../dom.js';

let minuteur;
export const fermerBarre = () => $('#barre').classList.remove('vu');

/** Message bref en bas d'écran, avec « Annuler » et, au besoin, un choix à faire. */
export function barre(texte, annuler = null, choix = []) {
  const b = $('#barre');
  const armer = () => { clearTimeout(minuteur); minuteur = setTimeout(fermerBarre, choix.length ? 9000 : 5000); };
  const puis = f => () => { f(); fermerBarre(); };
  remplir(b, el('span', {}, texte),
    choix.length > 0 && el('span', { class: 'c' }, choix.map(c =>
      el('button', { type: 'button', variables: { '--n': c.couleur }, onclick: puis(c.choisir) }, c.nom))),
    annuler && el('button', { type: 'button', class: 'ann', onclick: puis(annuler) }, 'Annuler'));
  b.onpointerenter = () => clearTimeout(minuteur);
  b.onpointerleave = armer;
  b.classList.add('vu');
  armer();
}
