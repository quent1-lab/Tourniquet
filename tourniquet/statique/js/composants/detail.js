// Tout ce qui concerne un item : dates, maîtrise, remarque. Volet sur PC, feuille basse sur téléphone.
import { dater, evaluer, noter, remarquer, retirer, valider } from '../actions.js';
import { $, el, icone, remplir } from '../dom.js';
import { aujourdhui, avancement, cela, fait, fois, lienLisa, nombre, R, regle } from '../suivi.js';
import { fermerBarre } from './barre.js';
import { droits, ouvrirCorrection } from './correction.js';
import { ton } from './module.js';
import { champNote } from './note.js';

const volet = $('dialog');
let finir = () => {};

export const detailOuvert = () => volet.open;

/** `change(tourAvant)` est appelé après chaque modification, pour que la page suive. */
export function ouvrirDetail(i, change, versRemarque = false) {
  const tour = () => avancement(i.module).tour;
  let enregistree = i.remarque;
  let minuteur;
  let retiree = null; // le tour noté qu'on vient de retirer : { cle, jour, note }, de quoi le remettre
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

  function oter(cle) {
    const jour = i.faits[cle].at(-1);
    const n = i.notes[cle]?.[i.faits[cle].length];
    retiree = n ? { cle, jour, note: n.note } : null;
    retirer(i, cle);
  }
  function remettre() {
    const { cle, jour, note } = retiree;
    retiree = null;
    valider(i, cle, jour);
    noter(i, cle, i.faits[cle].length, note);
  }

  function etape(e) {
    const { cle, nom, passages, notee } = e;
    const n = fois(i, cle);
    return el('div', {}, el('h3', {}, nom),
      el('div', { class: `hist${notee ? ' anoter' : ''}` }, i.faits[cle].slice(0, n).map((jour, p) => el('div', { class: ton(p + 1) }, el('i'),
        el('span', {}, e.a_part ? `N° ${p + 1}` : `Tour ${p + 1}`),
        el('input', { type: 'date', max: aujourdhui(), value: jour, 'aria-label': `Date, ${fait(e, p + 1)}`,
          onchange({ target }) {
            if (target.value && target.validity.valid) agir(() => dater(i, cle, p + 1, target.value));
            else target.value = jour ?? '';
          } }),
        notee && champNote(fait(e, p + 1), i.notes[cle]?.[p + 1], note => agir(() => noter(i, cle, p + 1, note))),
        p === i.faits[cle].length - 1 && el('button', { type: 'button', class: 'plus',
          'aria-label': `Retirer ${cela(e, p + 1)}, ${nom}`, onclick: () => agir(() => oter(cle)) }, icone('croix'))))),
      retiree?.cle === cle && el('p', { class: 'remettre', role: 'status' }, `${e.a_part ? fait(e, n + 1) : `Tour ${n + 1}`} retiré, avec sa note de ${nombre(retiree.note)}.`,
        el('button', { type: 'button', class: 'lien', onclick: () => agir(remettre) }, 'Remettre')),
      n < passages && el('button', { type: 'button', class: 'ajoute', onclick: () => agir(() => { retiree = null; valider(i, cle); }) },
        `Valider ${cela(e, n + 1)}`));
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
