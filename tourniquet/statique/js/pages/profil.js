import { envoyer } from '../api.js';
import { champ, el, formulaire } from '../dom.js';
import { carteImport } from './import.js';

export const titre = 'Profil';

function motDePasse() {
  const fait = el('p', { class: 'message', role: 'status' });
  return el('section', { class: 'carte' }, el('h2', {}, 'Mot de passe'), fait,
    formulaire({
      champs: [
        champ('actuel', 'Mot de passe actuel', { type: 'password', autocomplete: 'current-password' }),
        champ('nouveau', 'Nouveau mot de passe',
          { type: 'password', autocomplete: 'new-password', minlength: 10, maxlength: 200 }, '10 caractères au moins.'),
      ],
      bouton: 'Changer',
      async envoyer(valeurs, form) {
        fait.textContent = '';
        await envoyer('/compte/mot-de-passe', valeurs);
        form.reset();
        fait.textContent = 'Mot de passe changé. Vos autres appareils sont déconnectés.';
      },
    }));
}

export async function dessiner({ etat, demarrer }) {
  const { compte, version, source } = etat;
  return el('div', { class: 'profil' },
    el('div', { class: 'colonne' },
      el('section', { class: 'carte' }, el('h2', {}, compte.nom), el('p', { class: 'doux' }, compte.email),
        el('div', { class: 'rangee' },
          el('button', { class: 'second', async onclick() { await envoyer('/deconnexion'); await demarrer(); } }, 'Se déconnecter'))),
      motDePasse(),
      el('p', { class: 'doux' }, `Tourniquet ${version}, logiciel libre sous licence AGPL. `,
        el('a', { href: source, rel: 'noreferrer', target: '_blank' }, 'Code source'))),
    compte.role === 'admin' && await carteImport());
}
