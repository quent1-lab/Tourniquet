// Ce qu'il reste à faire d'ici les partiels, réparti par semaine. Tout se calcule, rien ne s'enregistre ni ne s'affiche ici.
// Un jour est une chaîne « 2027-02-05 » : elles se comparent telles quelles.
import { aPart, aujourdhui, avancement, duTour, fois, fragile, item, memoire, modules, planning, R, regle, sdds, semestres, tours } from './suivi.js';

const REEL_JOURS = 14; // jours passés à un rythme avant d'en donner la moyenne
const REEL_RECUL = 84; // elle ne regarde pas plus loin
const REEL_MARGE = 1.15; // au-delà, le planning demande nettement plus que d'habitude
const SEMAINE = 7;

// --- Jours ---
const midi = jour => new Date(`${jour}T12:00Z`);
export const plus = (jour, n) => { const d = midi(jour); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };
export const ecart = (a, b) => Math.round((midi(b) - midi(a)) / 864e5);
export const lundi = jour => plus(jour, -((midi(jour).getUTCDay() + 6) % 7));
export const semaineDe = l => Array.from({ length: SEMAINE }, (_, i) => plus(l, i));
export const dire = (jour, options = { day: 'numeric', month: 'long' }) => midi(jour).toLocaleDateString('fr-FR', { ...options, timeZone: 'UTC' });

// --- Rythme ---
export const rythme = cle => planning.rythmes.find(r => r.cle === cle);
const normal = () => rythme('normal');
export const periodeDe = jour => planning.periodes.findLast(p => p.debut <= jour && jour <= p.fin);
const rythmeDe = jour => rythme(periodeDe(jour)?.rythme) ?? normal();
const poids = jour => rythmeDe(jour).items / normal().items;
const somme = (liste, f) => liste.reduce((s, x) => s + f(x), 0);

// --- Partiels ---
export const aVenir = () => planning.partiels.filter(p => p.jour > aujourdhui()).sort((a, b) => a.jour.localeCompare(b.jour));
/** Le prochain partiel d'un module, et le nombre de tours à y avoir faits. */
export const cible = m => aVenir().find(p => p.modules[m.id]);
export const vises = (m, partiel = cible(m)) => Math.min(partiel?.modules[m.id] ?? 0, R.passages);
/** Ce qui reste à un item pour un partiel, dans l'ordre conseillé : { item, etape, rang }. Un tour n'a pas d'étape ; ce qui se compte
    à part vient après le tour réglé dans le profil, puis un par tour, et compte autant qu'un tour. */
export function taches(i, but = vises(i.module)) {
  if (!but) return [];
  const liste = [];
  for (let tour = tours(i) + 1; tour <= but; tour++) liste.push({ item: i, etape: null, rang: tour });
  for (const e of aPart(i)) {
    for (let n = fois(i, e.cle); n < e.passages; n++) liste.push({ item: i, etape: e, rang: Math.min((e.apres ?? 1) + n, but) + .5 });
  }
  return liste.sort((a, b) => a.rang - b.rang);
}
const aFaire = (m, but) => m.items.flatMap(i => taches(i, but)).sort((a, b) => a.rang - b.rang);
export const reste = (m, partiel = cible(m)) => aFaire(m, vises(m, partiel)).length;
/** Tout ce qu'un partiel demande sur un module, déjà fait ou non. */
export const demande = (m, partiel = cible(m)) => m.items.length * (vises(m, partiel) + somme(aPart(m), e => e.passages));

/** Un tour est fait le jour de sa dernière étape. Rien si aucune de ses étapes n'est datée (« Tu en es où ? »). */
export function finDuTour(i, tour) {
  if (!tour || tours(i) < tour) return null;
  return duTour(i).map(e => i.faits[e.cle][Math.min(tour, e.passages) - 1]).filter(Boolean).sort().at(-1) ?? null;
}

/** Le travail daté d'un item ou d'une SDD : { item, etape, n, jour }. Un tour fini n'a pas d'étape ; un DP ou un entraînement compte seul. */
function faitsDe(i, but = regle(i).passages) {
  const liste = [];
  for (let n = 1; n <= Math.min(tours(i), but); n++) liste.push({ item: i, etape: null, n, jour: finDuTour(i, n) });
  for (const e of aPart(i)) for (let n = 1; n <= fois(i, e.cle); n++) liste.push({ item: i, etape: e, n, jour: i.faits[e.cle][n - 1] });
  return liste.filter(x => x.jour);
}

/** Tout le travail fait, par jour : les items, puis les ECOS. */
export function faitsParJour() {
  const jours = {};
  for (const x of [...modules.flatMap(m => m.items), ...sdds()].flatMap(i => faitsDe(i))) (jours[x.jour] ??= []).push(x);
  for (const l of Object.values(jours)) l.sort((a, b) => Boolean(a.item.sdd) - Boolean(b.item.sdd) || Boolean(a.etape) - Boolean(b.etape));
  return jours;
}

const semestresDe = p => new Set(modules.filter(m => p.modules[m.id]).map(m => m.semestre));
/** Premier jour des révisions d'un partiel : celui choisi, sinon le lendemain du dernier partiel d'avant qui ne partage
    aucun semestre avec lui. Vide : rien à attendre. */
export function debutRevisions(partiel) {
  if (partiel.debut) return partiel.debut;
  const siens = semestresDe(partiel);
  const avant = planning.partiels.filter(p => p.jour < partiel.jour && ![...semestresDe(p)].some(s => siens.has(s))).map(p => p.jour).sort().at(-1);
  const jour = avant ? plus(avant, 1) : '';
  return jour < partiel.jour ? jour : ''; // deux partiels de suite : aucun jour entre eux, on n'attend pas
}
/** Le module a des jours de révision dès cette semaine. */
const commence = m => debutRevisions(cible(m)) <= plus(lundi(aujourdhui()), SEMAINE - 1);

function faitsCetteSemaine(m, but) {
  const debut = lundi(aujourdhui());
  return but ? m.items.flatMap(i => faitsDe(i, but)).filter(x => x.jour >= debut).sort((a, b) => Boolean(a.etape) - Boolean(b.etape)) : [];
}

/** Ce qui restait lundi se répartit du début des révisions jusqu'à la veille du partiel, selon le rythme de chaque jour. Pendant la semaine,
    l'objectif ne bouge donc pas ; un retard s'étale ensuite sur les semaines qui restent.
    `ajuster(partiel, module)` : tours visés, pour essayer un autre objectif. */
export function repartir(ajuster = (partiel, m) => vises(m, partiel)) {
  const semaines = new Map();
  const demandes = new Map(); // tours et DP par semaine normale, par module
  const departs = new Map(); // jour où cette demande commence, par partiel
  const debut = lundi(aujourdhui());
  for (const partiel of aVenir()) {
    const trajet = [];
    const depart = debutRevisions(partiel);
    departs.set(partiel, depart > aujourdhui() ? depart : aujourdhui());
    for (let l = debut; l < partiel.jour; l = plus(l, SEMAINE)) {
      trajet.push({ l, poids: somme(semaineDe(l).filter(j => j >= depart && j < partiel.jour), poids) });
      if (!semaines.has(l)) semaines.set(l, { lundi: l, modules: new Map(), taches: new Map(), total: 0 });
    }
    const total = somme(trajet, x => x.poids);
    for (const m of modules.filter(x => cible(x) === partiel)) {
      const but = ajuster(partiel, m);
      const faits = trajet[0].poids ? faitsCetteSemaine(m, but) : [];
      let liste = [...faits, ...aFaire(m, but)];
      const items = liste.length;
      demandes.set(m, items && (total ? items * SEMAINE / total : Infinity));
      let cumul = 0;
      let places = 0;
      for (const x of trajet) {
        cumul += x.poids;
        const n = total ? Math.round(items * cumul / total) - places : 0;
        const s = semaines.get(x.l);
        // L'avance prise cette semaine passe en dernier : les semaines suivantes montrent ce qui reste vraiment.
        if (x === trajet[0] && faits.length > n) liste = [...liste.slice(0, n), ...liste.slice(faits.length), ...liste.slice(n, faits.length)];
        s.taches.set(m, liste.slice(places, places + n));
        places += n;
        s.modules.set(m, n);
        s.total += n;
      }
    }
  }
  // Des révisions qui se suivent ne s'additionnent pas : on garde le moment le plus chargé.
  const pointes = [...departs.values()].map(des => ({ des, demande: somme([...demandes].filter(([m]) => departs.get(cible(m)) <= des && des < cible(m).jour), ([, x]) => x) }));
  const pointe = pointes.reduce((a, b) => (b.demande > a.demande ? b : a), { des: aujourdhui(), demande: 0 });
  return { semaines: [...semaines.values()], demandes, ...pointe };
}

/** Tout ce que l'écran montre : la semaine en cours, les suivantes, le prochain partiel. */
export function bilan() {
  const r = repartir();
  const [s, suite] = r.semaines;
  const parts = [...(s?.modules ?? [])].map(([m, but]) => {
    const faits = faitsCetteSemaine(m, vises(m));
    return { m, but, faits: faits.length, marques: [...faits.map(x => ({ ...x, fait: true })), ...s.taches.get(m).slice(faits.length)] };
  })
    .filter(x => x.but || (x.faits && (!s.total || commence(x.m)))); // l'avance prise sur un partiel plus lointain ne remplit pas la semaine
  const faits = somme(parts, x => x.faits);
  // Le reste du travail de la semaine, ECOS compris : il se montre, sans remplir l'objectif des partiels.
  const tout = Object.entries(faitsParJour()).filter(([j]) => j >= lundi(aujourdhui()) && j <= aujourdhui()).flatMap(([, l]) => l);
  return { ...r, parts, but: s?.total ?? 0, faits, enPlus: tout.length - faits, ecos: tout.filter(x => x.item.sdd).length, suite, partiel: aVenir()[0] };
}

/** Répartition indicative de ce qui est prévu dans une semaine sur ses jours : { jour: [{ m, etape }] }. */
export function prevusParJour({ semaines }) {
  const jours = {};
  const jour = aujourdhui();
  for (const s of semaines) {
    for (const partiel of aVenir()) {
      const liste = [...s.modules].filter(([m]) => cible(m) === partiel).flatMap(([m]) => {
        const l = s.taches.get(m).slice(s.lundi <= jour ? faitsCetteSemaine(m, vises(m)).length : 0);
        return l.map(({ etape }, i) => ({ m, etape, rang: (i + .5) / l.length })); // les modules s'entremêlent
      }).sort((a, b) => a.rang - b.rang);
      const libres = semaineDe(s.lundi).filter(j => j >= jour && j >= debutRevisions(partiel) && j < partiel.jour);
      const total = somme(libres, poids);
      let cumul = 0;
      let places = 0;
      for (const j of total ? libres : []) {
        cumul += poids(j);
        const fin = Math.round(liste.length * cumul / total);
        (jours[j] ??= []).push(...liste.slice(places, fin));
        places = fin;
      }
    }
  }
  return jours;
}

/** Tours et DP par semaine, ECOS compris, réellement faits à chaque rythme, une fois assez de jours passés. */
export function rythmeReel(faits = faitsParJour()) {
  const jour = aujourdhui();
  const debut = Object.keys(faits).filter(j => j >= plus(jour, -REEL_RECUL)).sort()[0];
  const parRythme = {};
  for (let j = debut; j && j < jour; j = plus(j, 1)) {
    const x = (parRythme[rythmeDe(j).cle] ??= { jours: 0, items: 0 });
    x.jours++;
    x.items += faits[j]?.length ?? 0;
  }
  return Object.fromEntries(Object.entries(parRythme).filter(([, x]) => x.jours >= REEL_JOURS)
    .map(([cle, x]) => [cle, Math.round(SEMAINE * x.items / x.jours)]));
}

/** Compare ce que le planning demande au maximum choisi et au rythme réel. `moins` : le tour de moins qui allège le plus. */
export function conseil({ demande, des, demandes, partiel }, reel) {
  if (!partiel || !demande) return null;
  const fait = reel[normal().cle];
  const trop = demande > normal().items || (fait > 0 && demande > fait * REEL_MARGE);
  if (!trop) return { trop, demande, des, moins: null };
  const essais = [...demandes.keys()].filter(m => vises(m) > 1).map(m => ({ m, partiel: cible(m), tours: vises(m) - 1,
    demande: repartir((p, x) => vises(x, p) - (x === m)).demande }));
  const moins = essais.filter(x => Number.isFinite(x.demande) && x.demande < demande - .5).sort((a, b) => a.demande - b.demande)[0];
  return { trop, demande, des, moins: moins ?? null };
}

// --- Séances ---

export const seancesDu = jour => planning.seances.filter(s => s.jour === jour)
  .map(s => ({ ...s, items: s.lignes.map(item).filter(Boolean) })).filter(s => s.items.length);

/** Étapes prévues et suivies ; aucune : le tour entier. */
export const etapesDe = s => R.etapes.filter(e => s.etapes.includes(e.cle));

/** Un item prévu est fait si chaque étape, ou à défaut un tour entier, porte la date de la séance ou une date plus récente.
    Une étape arrivée à son nombre de tours n'a plus rien à valider. */
export function prevuFait(s, i) {
  const recente = jours => jours.some(j => j && j >= s.jour);
  const etapes = etapesDe(s);
  return etapes.length ? etapes.every(e => recente(i.faits[e.cle]) || fois(i, e.cle) >= e.passages) : recente([finDuTour(i, tours(i))]);
}

// --- Semestre et module en cours ---

/** Celui choisi dans le profil, sinon celui du prochain partiel, sinon celui du dernier item travaillé. */
export function semestreCourant() {
  const remplis = semestres.filter(s => s.modules.some(m => m.items.length));
  const partiel = aVenir()[0];
  return remplis.find(s => s.id === R.semestre)
    ?? remplis.find(s => s.modules.some(m => partiel?.modules[m.id]))
    ?? memoire.dernier?.module.semestre
    ?? remplis.find(s => s.modules.some(m => m.items.length && !avancement(m).boucles))
    ?? remplis[0];
}

/** Le module à montrer d'abord : celui du dernier item travaillé s'il est du semestre, sinon le premier à avancer. */
export function moduleCourant() {
  const possibles = semestreCourant()?.modules.filter(m => m.items.length) ?? [];
  const dernier = memoire.dernier?.module;
  if (possibles.includes(dernier)) return dernier;
  return possibles.find(m => reste(m)) ?? possibles.find(m => !avancement(m).boucles)
    ?? possibles.find(m => !avancement(m).fini) ?? possibles[0] ?? modules[0];
}

/** Items proposés d'abord : tours et DP les moins avancés, puis les plus fragiles, puis l'ordre du module. */
export function aFaireDabord(n) {
  const partiel = aVenir()[0];
  const courant = semestreCourant();
  return modules.filter(m => cible(m) && (m.semestre === courant || cible(m) === partiel))
    .flatMap(m => m.items.map(i => ({ i, rang: taches(i)[0]?.rang }))).filter(x => x.rang)
    .sort((a, b) => a.rang - b.rang || (b.i.niveau === fragile().cle) - (a.i.niveau === fragile().cle))
    .slice(0, n).map(x => x.i);
}
