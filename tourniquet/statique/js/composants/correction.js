// Corriger, ajouter ou retirer un item du programme. Réservé à l'administration, et vaut pour tout le monde.
import { ajouterItem, corrigerItem, remettreItem, retirerItem } from '../actions.js';
import { $, champ, el, formulaire, icone, remplir } from '../dom.js';
import { charger, lienLisa, modules, R, semestres } from '../suivi.js';
import { barre, fermerBarre } from './barre.js';

/** Dit si le compte connecté administre le site ; le serveur le revérifie à chaque demande. */
export const droits = { admin: false };

const volet = $('dialog');
const refaire = () => dispatchEvent(new Event('redessiner'));

/** Ce que le serveur attend pour un item, tel qu'il est maintenant. */
const valeurs = i => ({ module: i.module.id, numero: i.numero, libelle: i.libelle, college: i.colleges[0] ?? '',
  autres_colleges: i.colleges.slice(1), lien_lisa: lienLisa(i) || '' });

/** Fait un changement, puis propose de le défaire. */
export async function changer(appel, texte, defaire) {
  await appel();
  refaire();
  barre(texte, async () => {
    try {
      await defaire();
    } catch (erreur) {
      barre(`Pas annulé. ${erreur.message}`);
    }
    refaire();
  });
}

/** Une adresse se relit mieux sans ses codes, sauf s'ils y sont indispensables. */
function lisible(lien) {
  const clair = decodeURI(lien);
  return /%|\s/.test(clair) ? lien : clair;
}

function choixModule(courant) {
  return el('label', { class: 'champ' }, 'Module', el('select', { name: 'module', required: true },
    semestres.filter(s => s.modules.length).map(s => el('optgroup', { label: s.nom }, s.modules.map(m =>
      el('option', { value: m.id, selected: m === courant }, m.numero === null ? m.nom : `Module ${m.numero}, ${s.nom}`))))));
}

const zone = (nom, etiquette, texte, lignes, aide = '', attributs = {}) => el('label', { class: 'champ' }, etiquette,
  el('textarea', { name: nom, rows: lignes, ...attributs }, texte), aide && el('small', {}, aide));

/** `i` : l'item à corriger ; sans lui, un nouvel item. */
export async function ouvrirCorrection(i = null) {
  if (!R) await charger();
  const avant = i && valeurs(i);
  const connus = [...new Set(modules.flatMap(m => m.items.flatMap(x => x.colleges)))].sort((a, b) => a.localeCompare(b, 'fr'));

  async function enregistrer(v) {
    const corps = { module: v.module, numero: v.numero === '' ? null : Number(v.numero), libelle: v.libelle, college: v.college,
      autres_colleges: v.autres.split('\n').filter(x => x.trim()), lien_lisa: v.lien_lisa.trim() };
    if (i) {
      const module = modules.find(m => m.id === v.module);
      await changer(() => corrigerItem(i.id, corps),
        module === i.module ? 'Item corrigé pour tout le monde' : `Item déplacé : ${module.nom}`, () => corrigerItem(i.id, avant));
    } else {
      let ident;
      await changer(async () => { ident = await ajouterItem(corps); }, 'Item ajouté pour tout le monde', () => retirerItem(ident));
    }
    volet.close();
  }

  const retrait = i && el('button', { type: 'button', class: 'second', async onclick(e) {
    e.target.disabled = true;
    try {
      await changer(() => retirerItem(i.id), 'Item retiré, rien n’est effacé', () => remettreItem(i.id));
      volet.close();
    } catch (erreur) {
      e.target.disabled = false;
      $('.message', volet).textContent = erreur.message;
    }
  } }, 'Retirer du programme');

  const form = formulaire({
    champs: [
      el('div', { class: 'duo' },
        champ('numero', 'Numéro', { required: false, type: 'number', min: 0, max: 99999, step: 1, value: i?.numero ?? '' }),
        choixModule(i?.module)),
      zone('libelle', 'Intitulé', i?.libelle ?? '', 3, '', { required: true, maxlength: 500 }),
      champ('college', 'Collège principal', { required: false, list: 'colleges', maxlength: 200, value: avant?.college ?? '' }),
      zone('autres', 'Autres collèges', avant?.autres_colleges.join('\n') ?? '', Math.max(2, avant?.autres_colleges.length ?? 0), 'Un par ligne.'),
      zone('lien_lisa', 'Fiche LISA', avant?.lien_lisa ? lisible(avant.lien_lisa) : '', 2, 'Colle l’adresse de la fiche. Vide : l’intitulé n’ouvre rien.'),
      el('datalist', { id: 'colleges' }, connus.map(c => el('option', { value: c }))),
    ],
    bouton: i ? 'Enregistrer' : 'Ajouter',
    envoyer: enregistrer,
  });
  if (retrait) form.append(retrait);
  remplir(volet, el('div', { class: 'det correction' },
    el('header', {}, el('h2', {}, i ? 'Corriger l’item' : 'Ajouter un item'),
      el('button', { type: 'button', class: 'fermer', 'aria-label': 'Fermer', onclick: () => volet.close() }, icone('croix'))),
    el('p', { class: 'avis' }, i ? 'Le changement vaut pour tout le monde. Les cases cochées, les dates et les remarques restent.'
      : 'L’item apparaît chez tout le monde, à la fin du module.'),
    form));
  fermerBarre();
  if (!volet.open) {
    volet.showModal();
    history.pushState({ volet: true }, '');
  }
  volet.scrollTop = 0;
}
