// Programme et avancement en mémoire, et tout ce qui s'en déduit. Aucun affichage ici.
import { lire } from './api.js';

export let R = null; // réglages de la personne : passages, étapes, niveaux, années, sessions, barème, lisa, semestre
export let semestres = [];
export let modules = [];
export let notes = [];
/** Dernier item travaillé : c'est lui que l'accueil propose de reprendre. */
export const memoire = { dernier: null, lu: 0 };
const parId = new Map();
let brut = '';

export const oublier = () => { R = null; brut = ''; };
export const item = id => parId.get(id);

/** Lit le serveur. Rend vrai si quelque chose a changé depuis la dernière lecture. */
export async function charger() {
  const [programme, suivi] = await Promise.all([lire('/programme'), lire('/suivi')]);
  const nouveau = JSON.stringify([programme, suivi]);
  memoire.lu = Date.now();
  if (R && nouveau === brut) return false;
  brut = nouveau;
  R = programme.reglages;
  parId.clear();
  semestres = programme.semestres;
  modules = [];
  for (const s of semestres) {
    for (const m of s.modules) {
      Object.assign(m, { semestre: s, annales: {} });
      modules.push(m);
      for (const i of m.items) {
        const faits = suivi.etapes[i.id] ?? {};
        Object.assign(i, {
          module: m,
          faits: Object.fromEntries(R.etapes.map(e => [e.cle, faits[e.cle] ?? []])),
          niveau: suivi.niveaux[i.id] ?? null,
          remarque: suivi.remarques[i.id] ?? '',
        });
        parId.set(i.id, i);
      }
    }
  }
  for (const a of suivi.annales) {
    const m = modules.find(x => x.id === a.module);
    if (m) (m.annales[cleSession(a.annee, a.session)] ??= []).push(a);
  }
  notes = suivi.notes;
  memoire.dernier = parId.get(suivi.dernier) ?? null;
  return true;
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
  sansAccent(`${i.numero ?? ''} ${i.libelle} ${college(i)}`).includes(sansAccent(recherche.trim()));

// --- Avancement ---
export const fois = (i, etape) => Math.min(i.faits[etape].length, R.passages);
export const tours = i => Math.min(...R.etapes.map(e => fois(i, e.cle)));
export const total = i => R.etapes.reduce((s, e) => s + fois(i, e.cle), 0);
export const commence = m => m.items.some(i => total(i) > 0);
export const pourcent = (m, etape) =>
  Math.round(100 * m.items.reduce((s, i) => s + fois(i, etape), 0) / (m.items.length * R.passages || 1));

export function avancement(m) {
  const boucles = m.items.length ? Math.min(...m.items.map(tours)) : 0;
  const tour = Math.min(boucles + 1, R.passages);
  const reste = m.items.filter(i => tours(i) < tour);
  return {
    tour, reste, boucles, fini: boucles >= R.passages, nombre: m.items.length, faits: m.items.length - reste.length,
    part: i => R.etapes.filter(e => fois(i, e.cle) >= tour).length / R.etapes.length,
  };
}

export const toursFaits = n => `${pluriel(n, 'tour')} ${n > 1 ? 'faits' : 'fait'}`;

/** Ce qu'on met en avant change avec l'avancement : le fait au début, le reste à la fin. */
export function phrase(m) {
  const x = avancement(m);
  if (x.fini) return ['Module terminé', `Les ${R.passages} tours sont faits sur les ${x.nombre} items.`];
  if (!commence(m)) return ['Tout neuf', `${pluriel(x.nombre, 'item')} à découvrir. Le premier suffit pour lancer le tour 1.`];
  if (x.boucles && !x.faits && !m.items.some(x.part)) {
    return [toursFaits(x.boucles), `Le tour ${x.tour} commence au prochain item.`];
  }
  if (x.faits * 2 < x.nombre) {
    return x.faits
      ? [`${pluriel(x.faits, 'item')} ${x.faits > 1 ? 'bouclés' : 'bouclé'}`, `sur les ${x.nombre} du module, tour ${x.tour} en cours.`]
      : [`Tour ${x.tour} lancé`, 'Les repères se remplissent à chaque étape.'];
  }
  const n = x.reste.length;
  return [n === 1 ? 'Plus qu’un item' : `Plus que ${n} items`, `pour boucler le tour ${x.tour} sur les ${x.nombre} du module.`];
}

/** L'action proposée : voir les derniers items, ou en reprendre un précis. */
export function action(m) {
  const x = avancement(m);
  if (x.fini || !x.reste.length) return null;
  if (x.reste.length <= 6 && x.faits) {
    return { texte: x.reste.length === 1 ? 'Voir le dernier' : `Voir les ${x.reste.length} derniers` };
  }
  const d = memoire.dernier;
  const i = d?.module === m && tours(d) < x.tour ? d : [...x.reste].sort((a, b) => x.part(b) - x.part(a))[0];
  const nom = i.libelle.length > 44 ? `${i.libelle.slice(0, 42).trimEnd()}…` : i.libelle;
  return { texte: `${total(i) ? 'Reprendre' : 'Commencer'} : ${nom}`, item: i };
}

export function etapesDuJour() {
  const jour = aujourdhui();
  let n = 0;
  for (const i of parId.values()) for (const e of R.etapes) n += i.faits[e.cle].filter(d => d === jour).length;
  return n;
}

/** Le module à montrer d'abord : celui du dernier item travaillé, sinon le premier dont aucun tour n'est bouclé ;
    ou le premier à finir du semestre choisi. */
export function moduleCourant() {
  const dernier = memoire.dernier?.module;
  const choisis = semestres.find(s => s.id === R.semestre)?.modules.filter(m => m.items.length) ?? [];
  if (!choisis.length) return dernier ?? modules.find(m => m.items.length && !avancement(m).boucles) ?? modules[0];
  return choisis.includes(dernier) ? dernier : choisis.find(m => !avancement(m).fini) ?? choisis[0];
}

// --- Maîtrise : les niveaux vont du plus fragile au plus solide ---
export const niveau = cle => R.niveaux.find(n => n.cle === cle);
export const fragile = () => R.niveaux[0];
export const solide = () => R.niveaux.at(-1);

// --- Annales ---
export const cleSession = (annee, session) => `${annee}|${session}`;
export const sessionsFaites = m =>
  R.annees.flatMap(a => Array.from({ length: R.sessions }, (_, s) => m.annales[cleSession(a, s + 1)])).filter(x => x?.length).length;
export const sessionsPrevues = () => R.annees.length * R.sessions;
