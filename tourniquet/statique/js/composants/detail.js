// Tout ce qui concerne un item : dates, maîtrise, remarque. Volet sur PC, feuille basse sur téléphone.
import { dater, evaluer, remarquer, retirer, valider } from '../actions.js';
import { $, el, icone, remplir } from '../dom.js';
import { aujourdhui, avancement, fois, lienLisa, R, regle } from '../suivi.js';
import { fermerBarre } from './barre.js';
import { droits, ouvrirCorrection } from './correction.js';
import { ton } from './module.js';

const volet = $('dialog');
let finir = () => {};

export const detailOuvert = () => volet.open;

/** `change(tourAvant)` est appelé après chaque modification, pour que la page suive. */
export function ouvrirDetail(i, change, versRemarque = false) {
  const tour = () => avancement(i.module).tour;
  let enregistree = i.remarque;
  let minuteur;
  const garder = () => {
    clearTimeout(minuteur);
    if (i.remarque.trim() === enregistree.trim()) return;
    remarquer(i, enregistree);
    enregistree = i.remarque;
  };

  function agir(f) {
    const avant = tour();
    f();
    change(avant);
    dessiner();
  }

  function etape({ cle, nom, passages }) {
    const n = fois(i, cle);
    return el('div', {}, el('h3', {}, nom),
      el('div', { class: 'hist' }, i.faits[cle].slice(0, n).map((jour, p) => el('div', { class: ton(p + 1) }, el('i'),
        el('span', {}, `Tour ${p + 1}`),
        el('input', { type: 'date', max: aujourdhui(), value: jour, 'aria-label': `Date, ${nom}, tour ${p + 1}`,
          onchange(e) {
            if (e.target.value && e.target.validity.valid) agir(() => dater(i, cle, p + 1, e.target.value));
            else e.target.value = jour ?? '';
          } }),
        p === i.faits[cle].length - 1 && el('button', { type: 'button', class: 'plus',
          'aria-label': `Retirer le tour ${p + 1}, ${nom}`, onclick: () => agir(() => retirer(i, cle)) }, icone('croix'))))),
      n < passages && el('button', { type: 'button', class: 'ajoute', onclick: () => agir(() => valider(i, cle)) },
        `Valider le tour ${n + 1}`));
  }

  function dessiner() {
    const haut = volet.scrollTop;
    const lien = lienLisa(i);
    remplir(volet, el('div', { class: 'det' },
      el('header', {}, el('span', { class: 'num' }, i.numero ?? '?'),
        el('button', { type: 'button', class: 'fermer', 'aria-label': 'Fermer', onclick: () => volet.close() }, icone('croix'))),
      el('div', {}, el('h2', {}, i.libelle), !i.sdd && el('p', { class: 'colleges' }, i.colleges.join(', ') || 'Collège à préciser')),
      lien && el('a', { class: 'lisa', href: lien, target: '_blank', rel: 'noreferrer' }, 'Ouvrir la fiche LISA'),
      el('div', {}, el('h3', {}, 'Maîtrise'), el('div', { class: 'seg' }, R.niveaux.map(n =>
        el('button', { type: 'button', variables: { '--n': n.couleur }, 'aria-pressed': String(i.niveau === n.cle),
          onclick: () => agir(() => evaluer(i, i.niveau === n.cle ? null : n.cle)) }, n.nom)))),
      regle(i).etapes.map(etape),
      el('label', {}, el('h3', {}, 'Remarque'),
        el('textarea', { rows: 3, maxlength: 2000, onblur: garder, oninput(e) {
          i.remarque = e.target.value;
          change();
          clearTimeout(minuteur);
          minuteur = setTimeout(garder, 700);
        } }, i.remarque),
        el('small', {}, 'N’écris jamais d’information sur un patient.')),
      droits.admin && !i.sdd && el('div', { class: 'corriger' }, el('button', { type: 'button', class: 'second', onclick() {
        garder();
        ouvrirCorrection(i);
      } }, 'Corriger cet item'))));
    volet.scrollTop = haut;
  }

  finir = garder;
  volet.className = 'pm';
  volet.setAttribute('aria-label', i.sdd ? 'Détail de la SDD' : 'Détail de l’item');
  volet.dataset.ton = i.module.ton;
  volet.style.setProperty('--mh', i.module.teinte);
  dessiner();
  fermerBarre();
  volet.showModal();
  history.pushState({ volet: true }, ''); // la touche Retour du téléphone ferme la feuille
  volet.scrollTop = 0;
  if (versRemarque) {
    const zone = $('textarea', volet);
    zone.focus();
    zone.scrollIntoView({ block: 'center' });
  }
}

volet.addEventListener('close', () => {
  finir();
  finir = () => {};
  if (history.state?.volet) history.back();
});
addEventListener('popstate', () => { if (volet.open) volet.close(); });
addEventListener('pagehide', () => finir());
volet.addEventListener('click', e => { if (e.target === volet) volet.close(); });
