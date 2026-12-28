// Construit un élément. Le texte passe toujours par des nœuds de texte : rien n'est lu comme du HTML.
export function el(nom, attributs = {}, ...enfants) {
  const e = document.createElement(nom);
  for (const [cle, valeur] of Object.entries(attributs)) {
    if (valeur === null || valeur === undefined || valeur === false) continue;
    if (cle.startsWith('on')) e.addEventListener(cle.slice(2), valeur);
    else if (cle === 'variables') for (const [v, x] of Object.entries(valeur)) e.style.setProperty(v, x);
    else e.setAttribute(cle, valeur === true ? '' : valeur);
  }
  e.append(...enfants.flat().filter(x => x !== null && x !== undefined && x !== false));
  return e;
}

/** Remplace le contenu d'un élément, sans afficher les valeurs vides d'une condition. */
export function remplir(parent, ...enfants) {
  parent.replaceChildren(...enfants.flat().filter(x => x !== null && x !== undefined && x !== false));
}

const TRACES = {
  accueil: 'M4 11l8-7 8 7v9h-5v-6H9v6H4z',
  semestre: 'M4 6h16M4 12h16M4 18h10',
  items: 'M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM16 16l4.5 4.5',
  ecos: 'M6 3v5a5 5 0 0 0 10 0V3M11 13v3a5 5 0 0 0 9 0v-2M20 14a2 2 0 1 0 0-4 2 2 0 0 0 0 4z',
  planning: 'M5 5h14v15H5zM5 10h14M9 3v4M15 3v4',
  avant: 'M15 5l-7 7 7 7',
  apres: 'M9 5l7 7-7 7',
  profil: 'M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM4 21c1-4 4-6 8-6s7 2 8 6',
  plus: 'M12 5v14M5 12h14',
  note: 'M5 4h14v11l-5 5H5zM9 9h6M9 13h3',
  croix: 'M6 6l12 12M18 6L6 18',
  aller: 'M5 12h14M13 6l6 6-6 6',
  coche: 'M5 12.5l4.5 4.5L19 7',
};

export function svg(nom, attributs = {}, ...enfants) {
  const e = document.createElementNS('http://www.w3.org/2000/svg', nom);
  for (const [cle, valeur] of Object.entries(attributs)) e.setAttribute(cle, valeur);
  e.append(...enfants.flat().filter(Boolean));
  return e;
}

export const icone = nom => svg('svg', { viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', 'stroke-width': 2.2,
  'stroke-linecap': 'round', 'stroke-linejoin': 'round', 'aria-hidden': 'true' }, svg('path', { d: TRACES[nom] }));

export const $ = (selecteur, dans = document) => dans.querySelector(selecteur);
export const large = () => matchMedia('(min-width:1000px)').matches;

/** Le presse-papiers n'existe qu'en HTTPS ; sinon, le texte reste sélectionné et la copie se fait à l'ancienne. */
export async function copier(saisie) {
  saisie.select();
  try {
    await navigator.clipboard.writeText(saisie.value);
    return true;
  } catch {
    return document.execCommand('copy');
  }
}

/** Champ de saisie avec son étiquette. */
export function champ(nom, etiquette, attributs = {}, aide = '') {
  return el('label', { class: 'champ' }, etiquette,
    el('input', { name: nom, required: true, ...attributs }), aide && el('small', {}, aide));
}

/** Formulaire qui affiche l'erreur du serveur et se bloque pendant l'envoi. */
export function formulaire({ champs, bouton, envoyer }) {
  const message = el('p', { class: 'message erreur', role: 'alert' });
  const valider = el('button', { class: 'principal' }, bouton);
  return el('form', {
    async onsubmit(e) {
      e.preventDefault();
      message.textContent = '';
      valider.disabled = true;
      try {
        await envoyer(Object.fromEntries(new FormData(e.target)), e.target);
      } catch (erreur) {
        message.textContent = erreur.message;
      } finally {
        valider.disabled = false;
      }
    },
  }, champs, message, valider);
}
