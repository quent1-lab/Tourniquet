// La note d'un tour, pour les étapes qui en reçoivent une.
import { el } from '../dom.js';
import { lireNote, nombre, R } from '../suivi.js';

/** Champ de note. `changer(note)` reçoit la note, ou rien si le champ est vidé. Une note impossible n'est pas prise. */
export function champNote(nom, actuelle, changer) {
  const texte = actuelle ? nombre(actuelle.note) : '';
  return el('input', { class: 'note', inputmode: 'decimal', autocomplete: 'off', maxlength: 6, placeholder: `/${R.bareme}`, value: texte,
    'aria-label': `Note sur ${actuelle?.bareme ?? R.bareme}, ${nom}`,
    onchange(e) {
      const note = lireNote(e.target.value);
      if (note === null && e.target.value.trim()) {
        e.target.value = texte;
        e.target.placeholder = `0 à ${R.bareme}`;
      } else if (e.target.value.trim() !== texte) changer(note);
    } });
}

/** Champ et bouton, pour la barre du bas. */
export function saisirNote(nom, noter) {
  const champ = el('input', { class: 'note', inputmode: 'decimal', autocomplete: 'off', maxlength: 6, placeholder: `Note sur ${R.bareme}`,
    'aria-label': `Note sur ${R.bareme}, ${nom}` });
  return el('form', { onsubmit(e) {
    e.preventDefault();
    const note = lireNote(champ.value);
    if (note === null) {
      champ.value = '';
      champ.placeholder = `Entre 0 et ${R.bareme}`;
      champ.focus();
    } else noter(note);
  } }, champ, el('button', {}, 'Noter'));
}
