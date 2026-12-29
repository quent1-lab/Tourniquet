import { enAttente } from '../actions.js';
import { envoyer, lire } from '../api.js';
import { carteComptes, carteProgramme, etatCopie, etatEnvoi, etatMiseAJour } from '../composants/administration.js';
import { carteAssistant } from '../composants/assistant.js';
import { barre } from '../composants/barre.js';
import { enColonnes } from '../composants/colonnes.js';
import { carteInstallation } from '../composants/installation.js';
import { carteAnnales, carteEcos, carteRevisions, carteStyle } from '../composants/reglages.js';
import { $, champ, el, formulaire } from '../dom.js';

export const titre = 'Profil';

/** Bouton qui déplie un formulaire sous la rangée. */
function deplier(nom, contenu) {
  contenu.hidden = true;
  return el('button', { type: 'button', class: 'second', 'aria-expanded': 'false', onclick(e) {
    contenu.hidden = !contenu.hidden;
    e.target.setAttribute('aria-expanded', String(!contenu.hidden));
    if (!contenu.hidden) $('input', contenu)?.focus();
  } }, nom);
}

function carteCompte(compte, demarrer) {
  const fait = el('p', { class: 'message', role: 'status' });
  const motDePasse = el('div', { class: 'deplie' }, fait, formulaire({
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
      fait.textContent = 'Mot de passe changé. Tes autres appareils et tes assistants sont déconnectés.';
    },
  }));
  return el('section', { class: 'carte' }, el('h2', {}, compte.nom), el('p', { class: 'aide' }, compte.email),
    el('div', { class: 'rangee' }, deplier('Changer le mot de passe', motDePasse),
      el('button', { type: 'button', class: 'second', async onclick() {
        await enAttente();
        try {
          await envoyer('/deconnexion');
        } catch (erreur) {
          return barre(`Pas déconnecté. ${erreur.message}`);
        }
        return demarrer({ sortie: true });
      } }, 'Se déconnecter')),
    motDePasse);
}

function carteDonnees(demarrer) {
  const suppression = el('div', { class: 'deplie' },
    el('p', {}, 'Ton compte, tes étapes, tes notes et tes remarques sont effacés tout de suite, sans retour possible. '
      + 'Télécharge-les d’abord si tu veux les garder. Les sauvegardes automatiques les oublient au bout de 30 jours.'),
    formulaire({
      champs: [champ('mot_de_passe', 'Ton mot de passe, pour confirmer', { type: 'password', autocomplete: 'current-password' })],
      bouton: 'Supprimer définitivement',
      async envoyer(valeurs) {
        await enAttente();
        await envoyer('/profil/suppression', valeurs);
        await demarrer({ sortie: true });
      },
    }));
  return el('section', { class: 'carte' }, el('h2', {}, 'Mes données'),
    el('p', { class: 'aide' }, 'Un tableau pour Excel, avec tes étapes, tes dates, ta maîtrise, tes remarques et tes notes.'),
    el('div', { class: 'rangee' },
      el('button', { type: 'button', class: 'second', async onclick() {
        await enAttente(); // le dernier geste doit être dans le fichier
        el('a', { href: '/api/v1/profil/export', download: 'tourniquet.xlsx' }).click();
      } }, 'Télécharger'),
      deplier('Supprimer mon compte', suppression)),
    suppression);
}

export async function dessiner({ etat, demarrer }) {
  const { compte, version, source } = etat;
  await enAttente();
  const [profil, administration] = await Promise.all([lire('/profil'), compte.role === 'admin' && Promise.all([carteComptes(compte), carteProgramme(), etatCopie(), etatEnvoi(), etatMiseAJour(), carteAssistant()])]);
  const [comptes, programme, copie, envoi, miseAJour, assistant] = administration || [];
  const page = el('div', { class: 'profil' }, copie, envoi, miseAJour,
    el('p', { class: 'doux' }, `Tourniquet ${version}, logiciel libre sous licence AGPL. `,
      el('a', { href: source, rel: 'noreferrer', target: '_blank' }, 'Code source')));
  return enColonnes(page, [carteStyle(profil), carteRevisions(profil), carteEcos(profil), carteAnnales(profil), carteCompte(compte, demarrer),
    assistant, carteInstallation(), carteDonnees(demarrer), comptes, programme].filter(Boolean));
}
