// Ce que l'utilisateur change. L'écran suit tout de suite ; le serveur reçoit les changements un par un, dans
// l'ordre. S'il en refuse un, l'écran revient en arrière et le dit.
import { envoyer, remplacer, supprimer } from './api.js';
import { barre } from './composants/barre.js';
import { aujourdhui, cleSession, memoire, notes, oublier, R } from './suivi.js';

let file = Promise.resolve();
export const enAttente = () => file;

function enregistrer(appel, revenir) {
  memoire.gestes++;
  file = file.then(appel).then(() => { dispatchEvent(new Event('enregistre')); }).catch(erreur => {
    revenir();
    dispatchEvent(new Event('redessiner'));
    barre(`Pas enregistré. ${erreur.message}`);
  });
}

/** Change un réglage. Le programme et l'avancement se relisent ensuite, une fois le réglage enregistré. */
export function regler(valeurs, revenir) {
  oublier();
  enregistrer(() => remplacer('/profil/reglages', valeurs), revenir);
}
export const choisirStyle = (style, revenir) => enregistrer(() => remplacer('/profil/style', { style }), revenir);

/** Un changement qui touche plus que l'écran en cours, à son tour dans la file. L'écran attend la réponse, puis tout se relit. */
function enLot(appel) {
  memoire.gestes++;
  const fait = file.then(appel);
  file = fait.catch(() => {}); // l'erreur revient à l'appelant
  return fait.then(rendu => { oublier(); return rendu; });
}
/** Rend l'identifiant de l'ajout, ou rien si ces tours y étaient déjà. */
export const completer = cibles => enLot(async () => (await envoyer('/suivi/lots', { cibles })).id);
export const defaire = ident => enLot(() => supprimer(`/suivi/lots/${ident}`));

// Programme, pour l'administration.
export const corrigerItem = (id, corps) => enLot(() => remplacer(`/admin/items/${id}`, corps));
export const ajouterItem = corps => enLot(async () => (await envoyer('/admin/items', corps)).id);
export const retirerItem = id => enLot(() => supprimer(`/admin/items/${id}`));
export const remettreItem = id => enLot(() => envoyer(`/admin/items/${id}/retablir`));

// Planning. `genre` : « partiels », « periodes », « seances » ou « ecos ».
export const ajouterAuPlanning = (genre, corps) => enLot(async () => (await envoyer(`/planning/${genre}`, corps)).id);
export const modifierAuPlanning = (genre, id, corps) => enLot(() => remplacer(`/planning/${genre}/${id}`, corps));
export const retirerDuPlanning = (genre, id) => enLot(() => supprimer(`/planning/${genre}/${id}`));
export const remettreAuPlanning = (genre, id) => enLot(() => envoyer(`/planning/${genre}/${id}/retablir`));
export const reglerRythmes = items => enLot(() => remplacer('/planning/rythmes', { items }));

export const commencer = () => envoyer('/profil/depart');

const chemin = i => `/suivi/items/${i.id}`;

export function valider(i, etape, jour = aujourdhui()) {
  const place = i.sdd ? 'derniereSdd' : 'dernier';
  const avant = memoire[place];
  const passage = i.faits[etape].push(jour);
  memoire[place] = i;
  enregistrer(() => envoyer(`${chemin(i)}/etapes/${etape}`, { passage, date: jour }),
    () => { i.faits[etape].length = Math.min(i.faits[etape].length, passage - 1); memoire[place] = avant; });
}

export function retirer(i, etape) {
  const passage = i.faits[etape].length;
  const jour = i.faits[etape].pop();
  const remettreNote = poserNote(i, etape, passage, null); // elle part avec son tour
  enregistrer(() => supprimer(`${chemin(i)}/etapes/${etape}/${passage}`), () => { i.faits[etape][passage - 1] = jour; remettreNote(); });
}

function poserNote(i, etape, passage, n) {
  const l = (i.notes[etape] ??= {});
  const avant = l[passage];
  if (n) l[passage] = n; else delete l[passage];
  return () => { if (avant) l[passage] = avant; else delete l[passage]; };
}

/** `note` : vide, elle s'efface. */
export function noter(i, etape, passage, note) {
  const revenir = poserNote(i, etape, passage, note === null ? null : { note, bareme: R.bareme });
  enregistrer(() => remplacer(`${chemin(i)}/etapes/${etape}/${passage}/note`, { note }), revenir);
}

export function dater(i, etape, passage, jour) {
  const avant = i.faits[etape][passage - 1];
  i.faits[etape][passage - 1] = jour;
  enregistrer(() => remplacer(`${chemin(i)}/etapes/${etape}/${passage}`, { date: jour }),
    () => { i.faits[etape][passage - 1] = avant; });
}

export function evaluer(i, niveau) {
  const avant = i.niveau;
  i.niveau = niveau;
  enregistrer(() => remplacer(`${chemin(i)}/maitrise`, { niveau }), () => { i.niveau = avant; });
}

/** La remarque s'enregistre quand la frappe s'arrête, ou dès qu'on quitte le champ. */
export function remarquer(i, avant) {
  const texte = i.remarque.trim();
  enregistrer(() => remplacer(`${chemin(i)}/remarque`, { texte }), () => { i.remarque = avant; });
}

export function noterAnnale(m, annee, session, note) {
  const liste = (m.annales[cleSession(annee, session)] ??= []);
  const n = { note };
  liste.push(n);
  enregistrer(async () => { n.id = (await envoyer('/suivi/annales', { module: m.id, annee, session, note })).id; },
    () => { liste.splice(liste.indexOf(n), 1); });
}

/** Retire un élément d'une liste ; rend la fonction qui l'y remet, à la même place. */
function retirerDe(liste, n, base) {
  const place = liste.indexOf(n);
  const remettre = () => { liste.splice(place, 0, n); };
  const oter = () => { liste.splice(liste.indexOf(n), 1); };
  oter();
  enregistrer(() => supprimer(`${base}/${n.id}`), remettre);
  return () => { remettre(); enregistrer(() => envoyer(`${base}/${n.id}/retablir`), oter); };
}

export const retirerAnnale = (liste, n) => retirerDe(liste, n, '/suivi/annales');
export const retirerNote = n => retirerDe(notes, n, '/suivi/notes');

export function ajouterNote(texte) {
  const n = { texte, cree_le: new Date().toISOString() };
  notes.unshift(n);
  enregistrer(async () => { n.id = (await envoyer('/suivi/notes', { texte })).id; }, () => { notes.splice(notes.indexOf(n), 1); });
}

export function modifierNote(n, texte) {
  const avant = n.texte;
  n.texte = texte;
  enregistrer(() => remplacer(`/suivi/notes/${n.id}`, { texte }), () => { n.texte = avant; });
}
