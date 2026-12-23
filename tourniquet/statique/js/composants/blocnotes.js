import { ajouterNote, modifierNote, retirerNote } from '../actions.js';
import { el, icone, remplir } from '../dom.js';
import { notes, quand } from '../suivi.js';
import { barre } from './barre.js';

const MONTREES = 3;

export function blocNotes() {
  let modifiee = null;
  let toutes = false;
  const liste = el('ul', { id: 'notes' });
  const saisie = el('textarea', { id: 'tbloc', rows: 2, maxlength: 5000, 'aria-label': 'Nouvelle note',
    placeholder: 'Une idée, un rappel, une info à garder',
    oninput: () => { valider.disabled = !saisie.value.trim(); },
    onkeydown: e => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) formulaire.requestSubmit(); } });
  const valider = el('button', { class: 'val', disabled: true }, 'Ajouter');
  const plus = el('button', { type: 'button', id: 'plusbloc', 'aria-expanded': 'false', 'aria-controls': 'fbloc',
    'aria-label': 'Écrire une note', onclick() {
      const ouvert = !formulaire.classList.contains('ouvert');
      if (!ouvert) vider();
      ouvrir(ouvert);
      if (ouvert) saisie.focus();
    } }, icone('plus'));
  const formulaire = el('form', { id: 'fbloc', onsubmit(e) {
    e.preventDefault();
    const texte = saisie.value.trim();
    if (!texte) return;
    const neuve = !modifiee;
    if (modifiee) modifierNote(modifiee, texte); else ajouterNote(texte);
    vider();
    ouvrir(false);
    dessiner(neuve);
  } }, saisie, el('div', { class: 'bas' }, el('span', {}, 'Jamais d’info sur un patient'), valider));

  function ouvrir(oui) {
    formulaire.classList.toggle('ouvert', oui);
    plus.setAttribute('aria-expanded', String(oui));
  }
  function vider() {
    modifiee = null;
    saisie.value = '';
    valider.textContent = 'Ajouter';
    valider.disabled = true;
  }
  function modifier(n) {
    modifiee = n;
    ouvrir(true);
    saisie.value = n.texte;
    valider.textContent = 'Enregistrer';
    valider.disabled = false;
    saisie.focus();
  }

  function dessiner(neuve = false) {
    const vues = toutes ? notes : notes.slice(0, MONTREES);
    const reste = notes.length - vues.length;
    remplir(liste,
      vues.map((n, rang) => el('li', { class: neuve && !rang && 'neuve' },
        el('div', { tabindex: 0, role: 'button', 'aria-label': `Modifier la note : ${n.texte}`, onclick: () => modifier(n),
          onkeydown(e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); modifier(n); } } },
        el('p', {}, n.texte), el('small', {}, quand(n.cree_le))),
        el('button', { type: 'button', 'aria-label': 'Supprimer la note', onclick() {
          if (modifiee === n) vider();
          const remettre = retirerNote(n);
          dessiner();
          barre('Note supprimée', () => { remettre(); dessiner(); });
        } }, icone('croix')))),
      notes.length > MONTREES && el('li', { class: 'vide' },
        el('button', { type: 'button', class: 'plusnotes', onclick() { toutes = !toutes; dessiner(); } },
          reste > 1 ? `Voir les ${reste} autres` : reste === 1 ? 'Voir la dernière' : 'Réduire la liste')));
  }

  dessiner();
  return el('section', { class: 'notes' }, el('div', { class: 'tn' }, el('h2', {}, 'Bloc-notes'), plus), formulaire, liste);
}
