import { lire, quandDeconnecte } from './api.js';
import { el, icone } from './dom.js';
import * as connexion from './pages/connexion.js';
import * as lien from './pages/lien.js';
import * as profil from './pages/profil.js';
import * as semestre from './pages/semestre.js';

// Une page : { titre, dessiner(contexte) → élément }. En ajouter une se fait ici.
const PAGES = { semestre, profil };
const vue = document.querySelector('#vue');
const nav = document.querySelector('.nav');
let etat = null;
let passage = 0;

const pageDemandee = () => PAGES[location.hash.slice(1)] ? location.hash.slice(1) : 'semestre';

async function afficher(page, nom = '') {
  const numero = ++passage;
  nav.hidden = !nom;
  nav.replaceChildren(...Object.entries(PAGES).map(([cle, p]) =>
    el('a', { href: `#${cle}`, 'aria-current': cle === nom && 'page' }, icone(cle), p.titre)));
  let contenu;
  try {
    contenu = await page.dessiner({ etat, demarrer });
  } catch (erreur) {
    contenu = el('p', { class: 'message erreur', role: 'alert' }, erreur.message);
  }
  if (numero !== passage) return; // une autre page a été demandée entre-temps
  document.title = `${page.titre} · Tourniquet`;
  vue.replaceChildren(contenu);
  vue.scrollTop = 0;
}

export async function demarrer() {
  // Le jeton d'un lien reçu quitte aussitôt la barre d'adresse et l'historique.
  const recu = location.hash.match(/^#lien=([\w-]+)$/);
  if (recu) {
    history.replaceState(null, '', '/');
    return afficher(lien.pour(recu[1]));
  }
  try {
    etat = await lire('/etat');
  } catch (erreur) {
    vue.replaceChildren(el('p', { class: 'message erreur', role: 'alert' }, erreur.message));
    return;
  }
  if (!etat.compte) return afficher(connexion);
  return afficher(PAGES[pageDemandee()], pageDemandee());
}

quandDeconnecte(demarrer);
addEventListener('hashchange', () => {
  if (location.hash.startsWith('#lien=') || !etat?.compte) demarrer();
  else afficher(PAGES[pageDemandee()], pageDemandee());
});
demarrer();
