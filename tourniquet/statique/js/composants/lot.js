// « Déjà faits » : sélection de plusieurs items dans la liste d'un module, puis leurs tours en une fois.
import { completer, defaire } from '../actions.js';
import { $, el, icone, large } from '../dom.js';
import { pluriel, R } from '../suivi.js';
import { barre, fermerBarre } from './barre.js';
import { choixNiveau, choixTours, commun, indique, lien, partout, refaire } from './tours.js';

const redessiner = () => dispatchEvent(new Event('redessiner'));

/** Message d'un ajout groupé, avec de quoi le défaire. */
export function annoncer(texte, ident) {
  barre(ident ? texte : 'Rien à ajouter : ces tours y étaient déjà.', ident && (async () => {
    try {
      await defaire(ident);
    } catch (erreur) {
      barre(`Pas annulé. ${erreur.message}`);
    }
    redessiner();
  }));
}

/** `items` et `liste` : ceux du module ; `vus()` : les items affichés ; `debut()` : à l'ouverture. */
export function selection({ items, liste, vus, debut }) {
  let choix = null; // { pris, vise, niveau, parEtape, suite }
  const panneau = el('div', { class: 'pied lot', hidden: true, role: 'region', 'aria-label': 'Items déjà faits' });
  const bouton = el('button', { type: 'button', class: 'puce bdeja', 'aria-pressed': 'false', onclick: basculer }, 'Déjà faits');

  function basculer() {
    choix = choix ? null : { pris: new Set(), vise: partout(0), niveau: null, parEtape: false, suite: false };
    fermerBarre();
    peindre();
    if (choix) debut();
  }
  function changer(valeurs) {
    Object.assign(choix, valeurs);
    peindre();
  }
  // En sélection, un appui n'importe où sur l'item le prend ou le laisse.
  liste.addEventListener('click', e => {
    const id = choix && e.target.closest('.item')?.dataset.id;
    if (!id) return;
    e.preventDefault();
    e.stopPropagation();
    if (!choix.pris.delete(id)) choix.pris.add(id);
    peindre();
  }, true);

  async function enregistrer(e) {
    e.target.disabled = true;
    const { pris, vise, niveau } = choix;
    try {
      const ident = await completer([{ items: [...pris], etapes: vise, niveau }]);
      redessiner(); // la page se refait, sélection fermée
      annoncer(`${pluriel(pris.size, 'item')} : tours enregistrés`, ident);
    } catch (erreur) {
      peindre();
      barre(`Pas enregistré. ${erreur.message}`);
    }
  }

  function reglages() {
    const { vise, niveau, parEtape } = choix;
    return el('div', { class: 'corps' },
      parEtape
        ? R.etapes.map(({ cle, nom, passages }) => el('div', { class: 'dl et1' }, el('span', {}, nom),
          choixTours(vise[cle], { max: passages, nom, choisir: n => changer({ vise: { ...vise, [cle]: n } }) })))
        : el('div', { class: 'dl' }, el('span', {}, 'Tours faits'),
          choixTours(commun([vise]), { depuis: 1, nom: 'sélection', choisir: n => changer({ vise: partout(n) }) })),
      lien(parEtape ? 'Même nombre partout' : 'Régler par étape', 'etapes',
        () => changer({ parEtape: !parEtape, vise: parEtape ? partout(commun([vise]) ?? 0) : vise })),
      choixNiveau(niveau, 'sélection', n => changer({ niveau: n })));
  }

  /** Accorde la liste et le panneau à la sélection ; à rappeler quand la liste se refait. */
  function peindre() {
    liste.classList.toggle('choisir', Boolean(choix));
    bouton.setAttribute('aria-pressed', String(Boolean(choix)));
    panneau.hidden = !choix;
    for (const ligne of liste.querySelectorAll('.item')) {
      const pris = Boolean(choix?.pris.has(ligne.dataset.id));
      const plus = $('.plus', ligne);
      ligne.classList.toggle('pris', pris);
      ligne.querySelectorAll('.nom,.ets,.nw').forEach(x => { x.inert = Boolean(choix); });
      $('.prise', plus)?.remove();
      plus.dataset.nom ??= plus.getAttribute('aria-label');
      if (choix) {
        plus.append(el('span', { class: 'prise' }, pris && icone('coche')));
        plus.setAttribute('aria-pressed', String(pris));
        plus.setAttribute('aria-label', `Choisir l’item ${items.find(i => i.id === ligne.dataset.id).numero ?? ''}`);
      } else {
        plus.removeAttribute('aria-pressed');
        plus.setAttribute('aria-label', plus.dataset.nom);
      }
    }
    if (!choix) return;
    const { pris, suite, vise } = choix;
    const affiches = vus();
    const tout = affiches.length > 0 && affiches.every(i => pris.has(i.id));
    // Sur téléphone, les réglages viennent après, pour ne pas cacher la liste pendant qu'on choisit.
    const regler = pris.size > 0 && (large() || suite);
    refaire(panneau,
      el('div', { class: 'l1' }, el('b', { 'aria-live': 'polite' }, pris.size ? pluriel(pris.size, 'item') : 'Touche les items déjà faits'),
        affiches.length > 0 && lien(tout ? 'Tout enlever' : `Tout prendre (${affiches.length})`, 'tout', () => {
          affiches.forEach(i => (tout ? pris.delete(i.id) : pris.add(i.id)));
          peindre();
        })),
      regler && reglages(),
      el('div', { class: 'bout' },
        regler && !large() ? lien('Retour', 'retour', () => changer({ suite: false })) : lien('Fermer', 'retour', basculer),
        regler ? el('button', { type: 'button', class: 'val', 'data-c': 'val', disabled: !indique(vise), onclick: enregistrer }, 'Enregistrer')
          : pris.size > 0 && el('button', { type: 'button', class: 'val', 'data-c': 'val', onclick: () => changer({ suite: true }) }, 'Continuer')));
  }
  return { bouton, panneau, peindre };
}
