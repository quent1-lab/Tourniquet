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
  semestre: 'M4 6h16M4 12h16M4 18h10',
  profil: 'M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8ZM4 21c0-4 3.6-6.5 8-6.5s8 2.5 8 6.5',
};

export function icone(nom) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  const trait = document.createElementNS('http://www.w3.org/2000/svg', 'path');
  for (const [k, v] of Object.entries({ viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor',
    'stroke-width': 2.2, 'stroke-linecap': 'round', 'stroke-linejoin': 'round', 'aria-hidden': true })) svg.setAttribute(k, v);
  trait.setAttribute('d', TRACES[nom]);
  svg.append(trait);
  return svg;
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
