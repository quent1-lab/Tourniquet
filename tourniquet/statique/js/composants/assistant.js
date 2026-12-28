// Relier un assistant au suivi : créer un accès, voir ceux qui existent, les retirer.
import { envoyer, lire, supprimer } from '../api.js';
import { champ, copier, el, formulaire, remplir } from '../dom.js';
import { quand } from '../suivi.js';
import { barre } from './barre.js';

const DROITS = [
  ['lire', 'Lire', 'Avancement, planning, annales', 'Lecture'],
  ['preparer', 'Lire et préparer', 'En plus : séances, partiels, périodes et rythme', 'Lecture et planning'],
  ['cocher', 'Lire, préparer et cocher', 'En plus : valider une étape, noter une maîtrise', 'Lecture, planning et étapes'],
];
const PROPOSE = 'preparer';
/** Ce qu'il faut taper dans l'assistant. Un seul est essayé pour l'instant. */
const NOM = 'Claude Code';
const commande = ({ adresse, cle }) =>
  `claude mcp add --transport http --scope user tourniquet ${adresse} --header "Authorization: Bearer ${cle}"`;

const droit = (type, attributs, nom, aide) => el('label', { class: 'droit' }, el('input', { type, ...attributs }),
  el('span', {}, el('b', {}, nom), el('small', {}, aide)));

function resume({ droits, textes, sdd, expire_le: fin, utilise_le: vu }) {
  const jour = quand(fin).toLowerCase();
  return [DROITS.find(([cle]) => cle === droits)[3] + (textes ? ', remarques et bloc-notes' : '') + (sdd ? ', import des SDD' : ''),
    vu ? `utilisé : ${quand(vu).toLowerCase()}` : 'pas encore utilisé',
    new Date(fin) > Date.now() ? `valable jusqu’au ${jour}` : 'arrivé à échéance'].join(', ');
}

export async function carteAssistant() {
  const boite = el('div', { role: 'status' });
  const liste = el('ul', { class: 'gens' });

  async function relire() {
    const acces = await lire('/acces');
    liste.hidden = !acces.length;
    remplir(liste, ...acces.map(a => el('li', {}, el('span', {}, a.nom, el('small', {}, resume(a))),
      el('button', { type: 'button', class: 'second', 'aria-label': `Retirer l’accès ${a.nom}`, async onclick() {
        try {
          await supprimer(`/acces/${a.id}`);
          boite.replaceChildren();
          await relire();
          barre('Accès retiré, la clé ne marche plus');
        } catch (erreur) { barre(erreur.message); }
      } }, 'Retirer'))));
  }

  function montrer(acces) {
    const texte = el('textarea', { class: 'commande', readonly: true, rows: 1, 'aria-label': 'Commande à coller' });
    texte.value = commande(acces);
    remplir(boite, el('div', { class: 'boite-lien' },
      el('p', {}, el('b', {}, 'Colle cette commande dans un terminal.'), ' Elle contient ta clé et ne sera plus affichée : garde-la pour toi.'),
      texte,
      el('button', { type: 'button', class: 'principal', async onclick(e) {
        const b = e.currentTarget;
        b.textContent = await copier(texte) ? 'Copiée' : 'Sélectionnée';
      } }, 'Copier la commande'),
      el('p', { class: 'aide' }, 'Puis demande par exemple : «\u00a0Prépare-moi trois séances de QCM avant mercredi.\u00a0»')));
    texte.style.height = `${texte.scrollHeight}px`; // toute la commande visible, quelle que soit la largeur
  }

  const relier = el('div', { class: 'deplie', hidden: true }, formulaire({
    champs: [
      champ('nom', 'Nom de cet accès', { maxlength: 60, value: NOM, autocomplete: 'off' }),
      el('fieldset', { class: 'droits' }, el('legend', {}, 'Il peut'),
        DROITS.map(([cle, nom, aide]) => droit('radio', { name: 'droits', value: cle, checked: cle === PROPOSE }, nom, aide))),
      droit('checkbox', { name: 'textes' }, 'Lire aussi mes remarques et mon bloc-notes', 'Ces textes sont envoyés au service de l’assistant'),
      droit('checkbox', { name: 'sdd' }, 'Importer des SDD', 'Change la liste de tous les étudiants de ton programme'),
    ],
    bouton: 'Créer l’accès',
    async envoyer(v, form) {
      const acces = await envoyer('/acces', { nom: v.nom, droits: v.droits, textes: Boolean(v.textes), sdd: Boolean(v.sdd) });
      form.reset();
      basculer(false);
      montrer(acces);
      await relire();
    },
  }));
  const bouton = el('button', { type: 'button', class: 'second', 'aria-expanded': 'false', onclick: () => basculer(relier.hidden) }, 'Relier un assistant');
  function basculer(ouvert) {
    relier.hidden = !ouvert;
    bouton.setAttribute('aria-expanded', String(ouvert));
    if (ouvert) boite.replaceChildren();
  }

  await relire();
  return el('section', { class: 'carte' }, el('h2', {}, 'Assistant'),
    el('p', { class: 'aide' }, `Relie ${NOM} à ton suivi : il voit où tu en es, répond à tes questions et prépare tes séances.`),
    liste, el('div', { class: 'rangee' }, bouton), relier, boite);
}
