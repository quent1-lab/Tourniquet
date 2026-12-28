// Programme et avancement en mémoire, et tout ce qui s'en déduit. Aucun affichage ici.
import { lire } from './api.js';

export let R = null; // réglages de la personne : passages (le plus grand nombre de tours), étapes et leurs passages, les mêmes pour les ECOS, niveaux, années, sessions, barème, lisa, semestre
export let semestres = [];
export let modules = [];
export let annees = []; // ECOS : { nom, modules } ; chaque module y a ses SDD dans `items`
export let notes = [];
export let planning = null; // partiels, périodes, rythmes et types de période ; les calculs sont dans objectifs.js
/** Dernier item travaillé : c'est lui que l'accueil propose de reprendre. Les SDD ont le leur. */
export const memoire = { dernier: null, derniereSdd: null, lu: 0, gestes: 0 }; // gestes : combien de changements depuis l'ouverture
const parId = new Map();
/** Toutes les SDD, une seule fois chacune. */
export const sdds = () => [...new Set(annees.flatMap(a => a.modules.flatMap(m => m.items)))];
let brut = '';

export const oublier = () => { R = null; brut = ''; };
export const item = id => parId.get(id);

export const telecharger = () => Promise.all([lire('/programme'), lire('/suivi'), lire('/planning')]);

/** Lit le serveur. Rend vrai si quelque chose a changé depuis la dernière lecture. */
export async function charger() {
  const donnees = await telecharger();
  memoire.lu = Date.now();
  return installer(donnees);
}

/** Met en mémoire ce que le serveur, ou la copie de l'appareil, a donné. */
export function installer(donnees) {
  const nouveau = JSON.stringify(donnees);
  if (R && nouveau === brut) return false;
  brut = nouveau;
  const [programme, suivi, plan] = donnees;
  R = programme.reglages;
  parId.clear();
  semestres = programme.semestres;
  modules = [];
  const suivre = (i, module, etapes) => {
    const faits = suivi.etapes[i.id] ?? {};
    parId.set(i.id, Object.assign(i, {
      module,
      faits: Object.fromEntries(etapes.map(e => [e.cle, faits[e.cle] ?? []])),
      notes: {}, // par étape notée, puis par tour : { note, bareme }
      niveau: suivi.niveaux[i.id] ?? null,
      remarque: suivi.remarques[i.id] ?? '',
    }));
  };
  for (const s of semestres) {
    for (const m of s.modules) {
      Object.assign(m, { semestre: s, annales: {} });
      modules.push(m);
      for (const i of m.items) suivre(i, m, R.etapes);
    }
  }
  for (const i of programme.ecos.sdd) suivre(Object.assign(i, { sdd: true, colleges: [] }), null, R.ecos.etapes);
  for (const { ligne, etape, passage, note, bareme } of suivi.notes_etapes) {
    const i = parId.get(ligne);
    if (i) (i.notes[etape] ??= {})[passage] = { note, bareme };
  }
  annees = programme.ecos.annees.map(a => {
    const annee = { id: a.nom, nom: a.nom };
    annee.modules = a.modules.map(({ id, sdd }) => {
      const { numero, nom, teinte, ton } = modules.find(m => m.id === id);
      const m = { id, numero, nom, teinte, ton, sdd: true, semestre: annee, items: sdd.map(x => parId.get(x)) };
      for (const i of m.items) i.module ??= m;
      return m;
    });
    return annee;
  });
  for (const a of suivi.annales) {
    const m = modules.find(x => x.id === a.module);
    if (m) (m.annales[cleSession(a.annee, a.session)] ??= []).push(a);
  }
  notes = suivi.notes;
  planning = plan;
  memoire.dernier = parId.get(suivi.dernier) ?? null;
  memoire.derniereSdd = parId.get(suivi.derniere_sdd) ?? null;
  return true;
}

/** Les données telles que le serveur les donnerait maintenant, changements récents compris. Rien si tout est à relire. */
export function instantane() {
  if (!R) return null;
  const [programme, suivi, plan] = JSON.parse(brut);
  for (const i of parId.values()) {
    suivi.etapes[i.id] = { ...suivi.etapes[i.id], ...i.faits };
    suivi.niveaux[i.id] = i.niveau;
    suivi.remarques[i.id] = i.remarque;
  }
  suivi.notes_etapes = [...parId.values()].flatMap(i => Object.entries(i.notes).flatMap(([etape, l]) =>
    Object.entries(l).map(([passage, n]) => ({ ligne: i.id, etape, passage: Number(passage), ...n }))));
  suivi.annales = modules.flatMap(m => Object.entries(m.annales).flatMap(([cle, l]) => {
    const [annee, session] = cle.split('|');
    return l.map(n => ({ ...n, module: m.id, annee, session: Number(session) }));
  }));
  return [programme, { ...suivi, notes, dernier: memoire.dernier?.id ?? null, derniere_sdd: memoire.derniereSdd?.id ?? null }, plan];
}

// --- Dates : celles de l'étudiant, pas celles du serveur ---
const iso = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
export const aujourdhui = () => iso(new Date());
export function quand(instant) {
  const d = new Date(instant);
  if (iso(d) === aujourdhui()) return 'Aujourd’hui';
  const annee = d.getFullYear() === new Date().getFullYear() ? {} : { year: 'numeric' };
  return d.toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', ...annee });
}

// --- Textes ---
export const pluriel = (n, mot) => `${n} ${mot}${n > 1 ? 's' : ''}`;
export const sansAccent = s => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
export const nombre = x => String(Math.round(x * 100) / 100).replace('.', ',');
export const college = i => i.colleges[0] ?? 'Collège à préciser';
export const court = m => (m.numero === null ? m.nom : `M${m.numero}`);
export const lienLisa = i => i.page_lisa && R.lisa + i.page_lisa.split('/').map(encodeURIComponent).join('/');
export const correspond = (i, recherche) =>
  sansAccent(`${i.numero ?? ''} ${i.libelle} ${i.sdd ? '' : college(i)}`).includes(sansAccent(recherche.trim()));

// --- Avancement ---
/** Étapes et tours prévus : ceux des items, ou ceux des SDD. `x` : l'un d'eux, ou un module. */
export const regle = x => (x.sdd ? R.ecos : R);
/** Une étape par sa clé, unique entre items et SDD. Chacune a son nombre de tours. */
export const etapeDe = cle => [...R.etapes, ...R.ecos.etapes].find(e => e.cle === cle);
export const prevus = cle => etapeDe(cle).passages;
export const fois = (i, etape) => Math.min(i.faits[etape].length, prevus(etape));
/** Les étapes qui font un tour, et celles comptées à part : DP, entraînements. */
export const duTour = x => regle(x).etapes.filter(e => !e.a_part);
export const aPart = x => regle(x).etapes.filter(e => e.a_part);
/** Tours bouclés. Une étape arrivée à son nombre n'en retient plus aucun : à 4, 4 et 2, les tours 3 et 4 se font à deux étapes. */
export const tours = i => {
  const { passages } = regle(i);
  return Math.min(...duTour(i).map(e => (fois(i, e.cle) >= e.passages ? passages : fois(i, e.cle))));
};
/** Tous les tours, et tout ce qui se compte à part. */
export const termine = i => tours(i) >= regle(i).passages && aPart(i).every(e => fois(i, e.cle) >= e.passages);
export const total = i => regle(i).etapes.reduce((s, e) => s + fois(i, e.cle), 0);
export const commence = m => m.items.some(i => total(i) > 0);
export const pourcent = (m, etape) =>
  Math.round(100 * m.items.reduce((s, i) => s + fois(i, etape), 0) / (m.items.length * prevus(etape) || 1));

export function avancement(m) {
  const { passages } = regle(m);
  const boucles = m.items.length ? Math.min(...m.items.map(tours)) : 0;
  const tour = Math.min(boucles + 1, passages);
  const bout = boucles >= passages; // les tours sont faits : il ne reste que ce qui se compte à part
  const reste = m.items.filter(i => (bout ? !termine(i) : tours(i) < tour));
  const encore = duTour(m).filter(e => e.passages >= tour); // celles que ce tour demande
  const part = i => (termine(i) ? 1 : aPart(m).reduce((s, e) => s + fois(i, e.cle) / e.passages, 0) / aPart(m).length);
  return {
    tour, reste, boucles, bout, fini: bout && !reste.length, nombre: m.items.length, faits: m.items.length - reste.length,
    part: bout ? part : i => encore.filter(e => fois(i, e.cle) >= tour).length / encore.length,
  };
}

/** « DP 2 », « Fiche, tour 2 ». */
export const fait = (e, n) => (e.a_part ? `${e.nom} ${n}` : `${e.nom}, tour ${n}`);
const enPhrase = e => (e.nom === e.nom.toUpperCase() ? e.nom : e.nom.toLowerCase()); // un sigle garde ses capitales
/** « le DP 2 », « l’entraînement 2 », « le tour 2 ». */
export const cela = (e, n) => (e.a_part ? `${/^[aeiouyéèê]/i.test(e.nom) && enPhrase(e) !== e.nom ? 'l’' : 'le '}${enPhrase(e)} ${n}` : `le tour ${n}`);
/** « 3 DP », « 2 entraînements ». */
export const compterEtape = (n, e) => (enPhrase(e) === e.nom ? `${n} ${e.nom}` : pluriel(n, enPhrase(e)));
/** Ce qui manque à un module à part des tours : « 3 DP ». */
export const manqueAPart = m => aPart(m).map(e => [e, m.items.reduce((s, i) => s + e.passages - fois(i, e.cle), 0)])
  .filter(([, n]) => n).map(([e, n]) => compterEtape(n, e)).join(' et ');

export const toursFaits = n => `${pluriel(n, 'tour')} ${n > 1 ? 'faits' : 'fait'}`;

/** « 3 items », « 1 SDD ». */
export const compter = (n, m) => (m.sdd ? `${n} SDD` : pluriel(n, 'item'));

/** Ce qu'on met en avant change avec l'avancement : le fait au début, le reste à la fin. */
export function phrase(m) {
  const x = avancement(m);
  const [e, un, premier] = m.sdd ? ['e', 'une SDD', 'La première'] : ['', 'un item', 'Le premier'];
  if (x.fini) return ['Module terminé', `Tout est fait sur les ${compter(x.nombre, m)}.`];
  if (x.bout) return [`Encore ${manqueAPart(m)}`, `pour finir le module. Les ${regle(m).passages} tours sont faits.`];
  if (!commence(m)) return ['Tout neuf', `${compter(x.nombre, m)} à découvrir. ${premier} suffit pour lancer le tour 1.`];
  if (x.boucles && !x.faits && !m.items.some(x.part)) {
    return [toursFaits(x.boucles), `Le tour ${x.tour} commence ${m.sdd ? 'à la prochaine SDD' : 'au prochain item'}.`];
  }
  if (x.faits * 2 < x.nombre) {
    return x.faits
      ? [`${compter(x.faits, m)} bouclé${e}${x.faits > 1 ? 's' : ''}`, `sur les ${x.nombre} du module, tour ${x.tour} en cours.`]
      : [`Tour ${x.tour} lancé`, 'Les repères se remplissent à chaque étape.'];
  }
  const n = x.reste.length;
  return [n === 1 ? `Plus qu’${un}` : `Plus que ${compter(n, m)}`, `pour boucler le tour ${x.tour} sur les ${x.nombre} du module.`];
}

/** L'action proposée : voir les derniers items, ou en reprendre un précis. */
export function action(m) {
  const x = avancement(m);
  if (x.fini || !x.reste.length) return null;
  if (x.reste.length <= 6 && x.faits) {
    return { texte: x.reste.length === 1 ? `Voir ${m.sdd ? 'la dernière' : 'le dernier'}` : `Voir les ${x.reste.length} derni${m.sdd ? 'ères' : 'ers'}` };
  }
  const d = m.sdd ? memoire.derniereSdd : memoire.dernier;
  const i = m.items.includes(d) && x.reste.includes(d) ? d : [...x.reste].sort((a, b) => x.part(b) - x.part(a))[0];
  const nom = i.libelle.length > 44 ? `${i.libelle.slice(0, 42).trimEnd()}…` : i.libelle;
  return { texte: `${total(i) ? 'Reprendre' : 'Commencer'} : ${nom}`, item: i };
}

/** Étapes validées aujourd'hui, sur les items ou sur les SDD selon le module. */
export function etapesDuJour(m) {
  const jour = aujourdhui();
  let n = 0;
  for (const i of parId.values()) if (Boolean(i.sdd) === Boolean(m.sdd)) for (const e of regle(m).etapes) n += i.faits[e.cle].filter(d => d === jour).length;
  return n;
}

// --- Maîtrise : les niveaux vont du plus fragile au plus solide ---
export const niveau = cle => R.niveaux.find(n => n.cle === cle);
export const fragile = () => R.niveaux[0];
export const solide = () => R.niveaux.at(-1);

// --- Notes ---
/** Une note tapée, à la virgule ou au point. Rien si elle n'est pas possible. */
export function lireNote(texte) {
  const note = /^\d+([.,]\d+)?$/.test(texte.trim()) ? parseFloat(texte.replace(',', '.')) : NaN;
  return note >= 0 && note <= R.bareme ? Math.round(note * 100) / 100 : null;
}
/** « Entraînement : 11, puis 14 sur 20 ». Vide sans note. */
export function phraseNotes(i) {
  return regle(i).etapes.filter(e => e.notee).flatMap(e => {
    const l = Object.values(i.notes[e.cle] ?? {}); // dans l'ordre des tours
    return l.length ? [`${e.nom} : ${l.map((n, k) => nombre(n.note) + (n.bareme === l[k + 1]?.bareme ? '' : ` sur ${n.bareme}`)).join(', puis ')}`] : [];
  }).join('. ');
}

// --- Annales ---
export const cleSession = (annee, session) => `${annee}|${session}`;
export const sessionsFaites = m =>
  R.annees.flatMap(a => Array.from({ length: R.sessions }, (_, s) => m.annales[cleSession(a, s + 1)])).filter(x => x?.length).length;
export const sessionsPrevues = () => R.annees.length * R.sessions;
