import { $, el, remplir } from '../dom.js';

let minuteur;
export const fermerBarre = () => $('#barre').classList.remove('vu');

/** Message bref en bas d'écran, avec « Annuler » et, au besoin, un choix à faire ou une saisie. */
export function barre(texte, annuler = null, choix = [], saisie = null) {
  const b = $('#barre');
  const armer = () => { clearTimeout(minuteur); minuteur = setTimeout(fermerBarre, choix.length || saisie ? 9000 : 5000); };
  const puis = f => () => { fermerBarre(); f(); }; // dans cet ordre : `f` peut ouvrir la suivante
  remplir(b, el('span', {}, texte),
    choix.length > 0 && el('span', { class: 'c' }, choix.map(c =>
      el('button', { type: 'button', variables: { '--n': c.couleur }, onclick: puis(c.choisir) }, c.nom))),
    saisie,
    annuler && el('button', { type: 'button', class: 'ann', onclick: puis(annuler) }, 'Annuler'));
  b.onpointerenter = () => clearTimeout(minuteur);
  b.onpointerleave = () => { if (!b.contains(document.activeElement)) armer(); };
  if (saisie) {
    saisie.addEventListener('focusin', () => clearTimeout(minuteur)); // on ne ferme pas pendant la frappe
    saisie.addEventListener('focusout', armer);
  }
  b.classList.add('vu');
  armer();
}

const refaire = () => dispatchEvent(new Event('redessiner'));

/** Fait un changement, puis propose de le défaire. */
export async function changer(appel, texte, defaire) {
  await appel();
  refaire();
  barre(texte, async () => {
    try {
      await defaire();
    } catch (erreur) {
      barre(`Pas annulé. ${erreur.message}`);
    }
    refaire();
  });
}
