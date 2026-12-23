import { envoyer } from '../api.js';
import { champ, el, formulaire } from '../dom.js';

const nouveau = () => champ('mot_de_passe', 'Mot de passe',
  { type: 'password', autocomplete: 'new-password', minlength: 10, maxlength: 200 }, '10 caractères au moins.');

/** Page ouverte par un lien d'invitation ou de nouveau mot de passe. */
export const pour = jeton => ({
  titre: 'Bienvenue',
  async dessiner({ demarrer }) {
    let lien;
    try {
      lien = await envoyer('/liens/consulter', { jeton });
    } catch (erreur) {
      return el('div', { class: 'entree carte' }, el('h1', {}, 'Lien expiré'),
        el('p', { class: 'doux' }, erreur.message),
        el('button', { class: 'principal', onclick: demarrer }, 'Aller à la connexion'));
    }
    const invitation = lien.type === 'invitation';
    return el('div', { class: 'entree carte' },
      el('h1', {}, invitation ? 'Bienvenue' : 'Nouveau mot de passe'),
      el('p', { class: 'doux' }, `Compte ${lien.email}`),
      formulaire({
        champs: [
          // Pour que le gestionnaire de mots de passe retienne la bonne adresse.
          el('input', { type: 'email', autocomplete: 'username', value: lien.email, hidden: true, readonly: true }),
          invitation && champ('nom', 'Ton prénom ou ton surnom', { autocomplete: 'given-name', maxlength: 100 }),
          nouveau(),
        ].filter(Boolean),
        bouton: invitation ? 'Créer mon compte' : 'Enregistrer',
        async envoyer(valeurs) {
          await envoyer(invitation ? '/liens/invitation' : '/liens/mot-de-passe', { jeton, ...valeurs });
          await demarrer();
        },
      }));
  },
});
