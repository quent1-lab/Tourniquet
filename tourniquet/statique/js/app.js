import { enAttente } from './actions.js';
import { lire, quandDeconnecte, quandReseau } from './api.js';
import { fermerBarre } from './composants/barre.js';
import { droits } from './composants/correction.js';
import { detailOuvert } from './composants/detail.js';
import { effacerCopie, garderCopie, lireCopie } from './copie.js';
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
import { suivreVersions } from './version.js';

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
  try {
    await suivi.charger();
  } catch (erreur) {
    const copie = erreur.code === 'reseau' && lireCopie();
    if (!copie) throw erreur;
    suivi.installer(copie.donnees);
    return;
  }
  garder();
}

const garder = () => garderCopie(etat, suivi.instantane());
const occupe = () => detailOuvert() || $('.choisir') || document.activeElement?.matches('input,textarea,select');

/** Relit le serveur sans déranger : ni pendant une saisie, ni par-dessus un geste fait entre-temps. */
async function relire() {
  const compte = etat.compte;
  for (;;) {
    await enAttente();
    const { gestes } = suivi.memoire;
    const donnees = await suivi.telecharger();
    while (occupe()) await new Promise(suite => { setTimeout(suite, 1000); });
    if (etat.compte !== compte) return;
    if (gestes !== suivi.memoire.gestes) continue;
    suivi.memoire.lu = Date.now();
    const change = suivi.installer(donnees);
    garder();
    if (change) await montrer({ garder: true });
    return;
  }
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

function entrer(nouveau) {
  etat = nouveau;
  droits.admin = etat.compte?.role === 'admin';
  if (etat.compte) appliquerStyle(etat.compte.style);
}

/** À l'ouverture : la copie de l'appareil d'abord, ce que dit le serveur ensuite. */
async function ouvrir() {
  const copie = location.hash.startsWith('#lien=') ? null : lireCopie();
  if (!copie) return demarrer();
  entrer(copie.etat);
  suivi.installer(copie.donnees);
  await montrer();
  return actualiser();
}

let enCours = false;
async function actualiser() {
  if (enCours) return;
  enCours = true;
  try {
    const nouveau = await lire('/etat');
    if (nouveau.compte?.email !== etat.compte.email) return await demarrer();
    entrer(nouveau);
    await relire();
  } catch { /* hors connexion : l'écran garde ce qu'il sait */ } finally {
    enCours = false;
  }
}

export async function demarrer() {
  // Le jeton d'un lien reçu quitte aussitôt la barre d'adresse et l'historique.
  const recu = location.hash.match(/^#lien=([\w-]+)$/);
  if (recu) {
    history.replaceState(null, '', '/');
    return afficher(lien.pour(recu[1]));
  }
  try {
    entrer(await lire('/etat'));
  } catch (erreur) {
    vue.replaceChildren(erreurVue(erreur));
    return;
  }
  if (!etat.compte) effacerCopie();
  suivi.oublier();
  fermerBarre();
  return etat.compte ? montrer() : afficher(connexion);
}

quandDeconnecte(demarrer);
quandReseau(joint => {
  const bandeau = $('.horsligne');
  if (bandeau.hidden === joint) return;
  bandeau.hidden = joint;
  const copie = !joint && lireCopie();
  bandeau.textContent = joint ? '' : `Hors connexion${copie ? `, ${date(copie.le)}` : ''}`;
});
// Du jour même, l'heure de la copie ; sinon sa date.
const date = instant => (new Date(instant).toDateString() === new Date().toDateString()
  ? new Date(instant).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' }) : suivi.quand(instant));
// Un geste enregistré entre dans la copie un instant plus tard, avec ceux qui le suivent.
let aGarder;
addEventListener('enregistre', () => { clearTimeout(aGarder); aGarder = setTimeout(async () => { await enAttente(); garder(); }, 1000); });
addEventListener('online', () => { if (etat?.compte) actualiser(); });
teinterCadre();
addEventListener('hashchange', () => {
  if (location.hash.startsWith('#lien=') || !etat?.compte) demarrer();
  else { fermerBarre(); montrer(); }
});
addEventListener('redessiner', e => { if (etat?.compte) montrer(e.detail ?? { garder: true }); });
matchMedia('(min-width:1000px)').addEventListener('change', () => { if (etat?.compte) montrer(); });

document.addEventListener('visibilitychange', async () => {
  if (document.hidden || !etat?.compte || !suivi.R || Date.now() - suivi.memoire.lu < RELIRE || occupe()) return;
  actualiser();
});
ouvrir();
suivreVersions(async () => { await enAttente(); return !occupe(); });
