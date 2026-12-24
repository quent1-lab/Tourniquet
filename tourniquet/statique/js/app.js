import { enAttente } from './actions.js';
import { lire, quandDeconnecte } from './api.js';
import { fermerBarre } from './composants/barre.js';
import { droits } from './composants/correction.js';
import { detailOuvert } from './composants/detail.js';
import { $, el, icone } from './dom.js';
import * as accueil from './pages/accueil.js';
import * as connexion from './pages/connexion.js';
import * as depart from './pages/depart.js';
import * as items from './pages/items.js';
import * as lien from './pages/lien.js';
import * as planning from './pages/planning.js';
import * as profil from './pages/profil.js';
import * as semestre from './pages/semestre.js';
import { appliquerStyle, teinterCadre } from './styles.js';
import * as suivi from './suivi.js';

// Une page : { titre, dessiner(contexte) → élément, suivi : a besoin du programme }. En ajouter une se fait ici.
const PAGES = { accueil, semestre, items, planning, profil };
const RELIRE = 60_000; // au retour sur l'onglet, délai avant de relire ce qu'un autre appareil a pu changer
const vue = $('#vue');
const nav = $('.nav');
let etat = null;
let passage = 0;

const demandee = () => (PAGES[location.hash.slice(1)] ? location.hash.slice(1) : 'accueil');
const rempli = () => suivi.modules.some(m => m.items.length);
const erreurVue = erreur => el('p', { class: 'message erreur', role: 'alert' }, erreur.message);

function menu(courante) {
  nav.hidden = !courante;
  if (!courante) return;
  const prenom = etat.compte.nom.split(' ')[0];
  nav.replaceChildren(...Object.entries(PAGES).map(([cle, p]) => el('a',
    { href: `#${cle}`, 'aria-current': cle === courante && 'page', 'aria-label': cle === 'profil' && `Profil de ${prenom}` },
    icone(cle), el('span', {}, cle === 'profil' ? prenom : p.titre))));
}

async function lireSuivi() {
  if (suivi.R) return;
  await enAttente();
  await suivi.charger();
}

async function contenu(page) {
  try {
    if (page.suivi) await lireSuivi();
    if (page.suivi && !rempli()) {
      return el('div', { class: 'entree carte' }, el('h1', {}, 'Programme vide'),
        el('p', { class: 'doux' }, 'Il se remplit depuis le profil d’un compte d’administration.'));
    }
    return await page.dessiner({ etat, demarrer });
  } catch (erreur) {
    return erreurVue(erreur);
  }
}

async function afficher(page, nom = '', { garder = false } = {}) {
  const numero = ++passage;
  const nouveau = await contenu(page);
  if (numero !== passage) return; // une autre page a été demandée entre-temps
  const defile = garder && [...vue.querySelectorAll('.defile')].map(d => d.scrollTop);
  menu(nom);
  document.title = `${page.titre} · Tourniquet`;
  vue.replaceChildren(nouveau);
  if (defile) vue.querySelectorAll('.defile').forEach((d, i) => { d.scrollTop = defile[i] ?? 0; });
  else { scrollTo(0, 0); vue.scrollTop = 0; }
  if (!garder) { vue.style.animation = 'none'; void vue.offsetWidth; vue.style.animation = ''; }
}

/** « Tu en es où ? » passe avant tout à la première connexion, sans menu ; jamais si le programme est vide. */
async function montrer(options) {
  const voulu = location.hash === '#depart';
  if (voulu || !etat.compte.depart) {
    try {
      await lireSuivi();
      if (rempli()) return afficher(depart, '', options);
    } catch { /* la page demandée dira l'erreur */ }
  }
  const nom = voulu ? 'profil' : demandee();
  return afficher(PAGES[nom], nom, options);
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
    vue.replaceChildren(erreurVue(erreur));
    return;
  }
  droits.admin = etat.compte?.role === 'admin';
  if (etat.compte) appliquerStyle(etat.compte.style);
  suivi.oublier();
  fermerBarre();
  return etat.compte ? montrer() : afficher(connexion);
}

quandDeconnecte(demarrer);
teinterCadre();
addEventListener('hashchange', () => {
  if (location.hash.startsWith('#lien=') || !etat?.compte) demarrer();
  else { fermerBarre(); montrer(); }
});
addEventListener('redessiner', e => { if (etat?.compte) montrer(e.detail ?? { garder: true }); });
matchMedia('(min-width:1000px)').addEventListener('change', () => { if (etat?.compte) montrer(); });

document.addEventListener('visibilitychange', async () => {
  if (document.hidden || !etat?.compte || !suivi.R || Date.now() - suivi.memoire.lu < RELIRE) return;
  await enAttente();
  const occupe = () => detailOuvert() || $('.choisir') || document.activeElement?.matches('input,textarea,select');
  if (occupe()) return;
  try {
    if (await suivi.charger()) montrer({ garder: true });
  } catch { /* hors ligne : l'écran garde ce qu'il sait */ }
});
demarrer();
