// Cartes du profil réservées à l'administration : comptes et programme.
import { envoyer, lire } from '../api.js';
import { enAttente, remettreItem, retirerItem } from '../actions.js';
import { champ, copier, el, formulaire, remplir } from '../dom.js';
import { importSdd } from './importsdd.js';
import { preparerImport } from '../pages/import.js';
import { pluriel, quand } from '../suivi.js';
import { barre, changer } from './barre.js';
import { ouvrirCorrection } from './correction.js';

const JOUR = 86_400_000;
const bouton = (nom, onclick) => el('button', { type: 'button', class: 'second', onclick }, nom);
const personne = (nom, aide, ...boutons) => el('li', {}, el('span', {}, nom, el('small', {}, aide)),
  boutons.some(Boolean) && el('div', { class: 'rangee' }, boutons));

export async function carteComptes(compte) {
  const boite = el('div', { role: 'status' });
  const liste = el('ul', { class: 'gens' });

  function montrerLien(titre, duree, lien) {
    const saisie = el('input', { readonly: true, value: lien, 'aria-label': 'Lien à envoyer' });
    remplir(boite, el('div', { class: 'boite-lien' },
      el('p', {}, el('b', {}, titre), el('br'), `Copie-le maintenant : il ne sera plus affiché. Il marche une seule fois, pendant ${duree}.`),
      el('div', { class: 'ligne-lien' }, saisie, el('button', { type: 'button', class: 'principal', async onclick(e) {
        const b = e.currentTarget;
        b.textContent = await copier(saisie) ? 'Copié' : 'Sélectionné';
      } }, 'Copier'))));
  }
  async function inviter(email, titre = `Lien d’invitation pour ${email}`) {
    const { lien } = await envoyer('/admin/invitations', { email });
    montrerLien(titre, '7 jours', lien);
    await relire();
  }
  /** Une demande hors formulaire : son échec se dit dans la barre. */
  const tenter = f => async () => { try { await f(); } catch (erreur) { barre(erreur.message); } };

  async function relire() {
    const { comptes, invitations } = await lire('/admin/comptes');
    remplir(liste,
      ...invitations.map(({ email, expire_le: fin }) => personne(email,
        `Invitation en attente, encore ${pluriel(Math.max(1, Math.round((new Date(fin) - Date.now()) / JOUR)), 'jour')}`,
        bouton('Nouveau lien', tenter(() => inviter(email, `Nouveau lien pour ${email}, l’ancien ne marche plus`))),
        bouton('Annuler', tenter(async () => {
          await envoyer('/admin/invitations/annulation', { email });
          boite.replaceChildren();
          await relire();
          barre('Invitation annulée, le lien ne marche plus');
        })))),
      ...comptes.map(({ email, nom, cree_le: debut }) => personne(email === compte.email ? `${nom} (toi)` : nom,
        `${email}, inscription : ${quand(debut).toLowerCase()}`,
        email !== compte.email && bouton('Mot de passe oublié', tenter(async () => {
          const { lien } = await envoyer('/admin/liens/mot-de-passe', { email });
          montrerLien(`Lien pour que ${nom} choisisse un nouveau mot de passe`, '24 heures', lien);
        })))));
  }
  await relire();
  return el('section', { class: 'carte' }, el('h2', {}, 'Comptes'),
    el('p', { class: 'aide' }, 'Crée un lien et envoie-le toi-même. Tu ne vois pas l’avancement des autres.'),
    el('div', { class: 'inviter' }, formulaire({
      champs: [champ('email', 'Adresse de la personne invitée', { type: 'email', autocomplete: 'off', maxlength: 254 })],
      bouton: 'Créer le lien',
      async envoyer({ email }, form) {
        await inviter(email.trim());
        form.reset();
      },
    })), boite, liste);
}

/** Une sauvegarde restée sur le serveur disparaît avec lui : l'administration voit l'âge de la dernière copie sortie. */
export async function etatCopie() {
  const { le } = await lire('/admin/copie');
  const alerte = !le || Date.now() - new Date(le) > 2 * JOUR;
  const heure = le && new Date(le).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' });
  return el('p', { class: alerte ? 'doux alerte' : 'doux' }, le
    ? `Dernière copie des sauvegardes hors du serveur : ${quand(le).toLowerCase()} à ${heure}${alerte ? ', il y a plus de deux jours' : ''}.`
    : 'Aucune copie des sauvegardes hors du serveur.');
}

/** Envoi chiffré de la nuit : rien tant qu'il n'a jamais servi, puis son âge, son échec et la fin prochaine du lien. */
export async function etatEnvoi() {
  const { envoi } = await lire('/admin/envoi');
  if (!envoi) return null;
  const { reussie, echec, expire } = envoi;
  const moment = le => `${quand(le).toLowerCase()} à ${new Date(le).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' })}`;
  const vieille = !reussie || Date.now() - new Date(reussie) > 2 * JOUR;
  const reste = expire && new Date(expire) - Date.now();
  const bientot = expire && reste < 30 * JOUR;
  const fin = bientot && new Date(expire).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' });
  return el('p', { class: echec || vieille || bientot ? 'doux alerte' : 'doux' }, [
    echec && `L’envoi chiffré a échoué, ${moment(echec.le)}. ${echec.raison}`,
    reussie ? `Dernière sauvegarde chiffrée envoyée : ${moment(reussie)}${vieille ? ', il y a plus de deux jours' : ''}.` : 'Aucune sauvegarde chiffrée envoyée.',
    bientot && (reste > 0 ? `Le lien d’envoi expire le ${fin} : il faut le renouveler.` : `Le lien d’envoi a expiré le ${fin}.`),
  ].filter(Boolean).join(' '));
}

/** Rien à dire quand la dernière mise à jour automatique a réussi. */
export async function etatMiseAJour() {
  const { echec } = await lire('/admin/mise-a-jour');
  if (!echec) return null;
  const quoi = echec.version ? `La mise à jour ${echec.version} a échoué, ${quand(echec.le).toLowerCase()}` : 'Une mise à jour a échoué';
  return el('p', { class: 'doux alerte', role: 'status' }, `${quoi}. Le site tourne avec la version précédente.`);
}

export async function carteProgramme() {
  const retires = el('div');
  async function relire() {
    const items = await lire('/admin/items/retires');
    remplir(retires, items.length > 0 && el('h3', {}, 'Items retirés'),
      items.length > 0 && el('ul', { class: 'gens' }, items.map(i => personne(`${i.numero ?? '?'} ${i.libelle}`, i.module,
        bouton('Remettre', async () => {
          try {
            await changer(() => remettreItem(i.id), 'Item remis dans le programme', () => retirerItem(i.id));
          } catch (erreur) { barre(erreur.message); }
        })))));
  }
  const sdd = importSdd();
  const [{ commande, rapport }] = await Promise.all([preparerImport(relire), relire()]);
  return el('section', { class: 'carte' }, el('h2', {}, 'Programme'),
    el('p', { class: 'aide' }, 'Pour corriger un item, ouvre son détail puis « Corriger cet item ». Un import se relit avant de s’appliquer.'),
    el('div', { class: 'rangee' }, bouton('Ajouter un item', async () => {
      await enAttente();
      try { await ouvrirCorrection(); } catch (erreur) { barre(erreur.message); }
    }), commande, sdd.commande),
    rapport, sdd.contenu, retires);
}
