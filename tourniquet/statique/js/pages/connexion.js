import { envoyer } from '../api.js';
import { champ, el, formulaire } from '../dom.js';

export const titre = 'Connexion';

export function dessiner({ etat, demarrer }) {
  return el('div', { class: 'entree' },
    el('div', { class: 'carte' },
      el('h1', {}, 'Bonjour'),
      el('p', { class: 'doux' }, 'Connectez-vous pour retrouver vos révisions.'),
      formulaire({
        champs: [
          champ('email', 'Adresse électronique', { type: 'email', autocomplete: 'username' }),
          champ('mot_de_passe', 'Mot de passe', { type: 'password', autocomplete: 'current-password' }),
        ],
        bouton: 'Se connecter',
        async envoyer(valeurs) { await envoyer('/connexion', valeurs); await demarrer(); },
      })),
    el('p', { class: 'rangee doux' }, 'Tourniquet est un logiciel libre. ',
      el('a', { href: etat.source, rel: 'noreferrer', target: '_blank' }, 'Code source')));
}
