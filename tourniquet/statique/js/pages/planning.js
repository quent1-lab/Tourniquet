import { modifierAuPlanning } from '../actions.js';
import { barre, changer } from '../composants/barre.js';
import { corpsPartiel, ouvrirElement, ouvrirJour, ouvrirRythme } from '../composants/calendrier.js';
import { couleur } from '../composants/module.js';
import { enPlus, joursAvant, jourCourt, jourLong, nomType, unites } from '../composants/semaine.js';
import { refaire } from '../composants/tours.js';
import { el, icone } from '../dom.js';
import { bilan, conseil, demande, dire, ecart, faitsParJour, lundi, plus, prevusParJour, reste, rythmeReel, seancesDu, semaineDe, vises } from '../objectifs.js';
import { aPart, aujourdhui, court, modules, planning, pluriel, R, sdds } from '../suivi.js';

export const titre = 'Planning';
export const suivi = true;

const JOURS = ['Lun', 'Mar', 'Mer', 'Jeu', 'Ven', 'Sam', 'Dim'];
const ceMois = () => aujourdhui().slice(0, 7);
const etat = { mois: null, vue: 'mois' };
const jauge = (part, attributs = {}) => el('span', { class: 'fil', ...attributs, variables: { '--v': Math.min(1, part) } });

// --- Colonne de gauche : le prochain partiel et le rythme ---

function cartePartiel({ partiel }) {
  if (!partiel) {
    return el('section', { class: 'carte prochain' }, el('h2', {}, 'Aucun partiel'),
      el('p', { class: 'aide' }, 'Ajoute une date : les jours se remplissent tout seuls.'),
      el('button', { type: 'button', class: 'principal', onclick: () => ouvrirElement('partiel', {}, { ajoute }) }, 'Ajouter un partiel'));
  }
  const suivis = modules.filter(m => m.items.length && partiel.modules[m.id]).map(m => ({ m, but: vises(m, partiel), manque: reste(m, partiel) }));
  return el('section', { class: 'carte prochain' },
    el('div', { class: 'titre' }, el('h2', {}, partiel.nom), el('button', { type: 'button', class: 'lien', onclick: () => ouvrirElement('partiel', partiel) }, 'Modifier')),
    el('p', { class: 'gros' }, joursAvant(partiel)), el('p', { class: 'aide' }, jourLong(partiel.jour)),
    suivis.map(({ m, but, manque }) => el('div', { class: 'viseur pm', ...couleur(m) },
      el('span', {}, el('b', {}, court(m)), ` ${pluriel(but, 'tour')}`),
      jauge(1 - manque / demande(m, partiel), { 'aria-hidden': 'true' }),
      el('small', {}, manque ? `${manque} à faire` : 'Prêt'))));
}

function carteRythme(b, reel) {
  const c = conseil(b, reel);
  return el('section', { class: 'carte rythme' },
    el('div', { class: 'titre' }, el('h2', {}, 'Mon rythme'), el('button', { type: 'button', class: 'lien', onclick: ouvrirRythme }, 'Régler')),
    el('p', { class: 'aide' }, unites('par semaine')),
    planning.rythmes.filter(r => r.items).map(r => {
      const fait = reel[r.cle];
      return el('div', { class: 'allure' }, el('span', {}, r.nom), jauge((fait ?? 0) / r.items, { 'aria-hidden': 'true' }),
        el('b', {}, fait === undefined ? el('small', {}, `${r.items} max`) : [String(fait), el('small', {}, `sur ${r.items}`)]));
    }),
    c && avis(c, reel));
}

function avis({ trop, demande: voulu, des, moins }, reel) {
  if (!trop) return reel.normal === undefined ? null : el('p', { class: 'avis' }, 'Tu es dans les temps.');
  return el('div', { class: 'avis' },
    el('p', {}, Number.isFinite(voulu) ? `Il faudrait en faire ${Math.round(voulu)} par semaine normale${des > aujourdhui() ? `, à partir du ${dire(des)}` : ''}.` : 'Aucun jour de travail avant le partiel.'),
    moins ? el('button', { type: 'button', class: 'val', onclick: () => viser(moins) },
      `${court(moins.m)} : viser ${pluriel(moins.tours, 'tour')}`, el('small', {}, `soit ${Math.round(moins.demande)} par semaine`))
      : el('p', {}, 'Déplace une période ou vise moins de tours.'));
}

function viser({ m, partiel, tours }) {
  const texte = `${m.nom} : ${pluriel(tours, 'tour')} ${tours > 1 ? 'visés' : 'visé'}`;
  const poser = vus => modifierAuPlanning('partiels', partiel.id, { ...corpsPartiel(partiel), modules: vus });
  changer(() => poser({ ...partiel.modules, [m.id]: tours }), texte, () => poser(partiel.modules)).catch(erreur => barre(`Pas enregistré. ${erreur.message}`));
}

// --- Calendrier ---

/** Un carré par tour, un rond par DP, un losange par travail d'ECOS ; vide, c'est prévu. */
const marque = (m, etape, plein) => el('i', { class: `pm${plein ? ' ok' : ''}${m.sdd ? ' ec' : etape ? ' dp' : ''}`, ...couleur(m) });

function caseJour(jour, colonne, { faits, prevus, mois, premier }) {
  const f = faits[jour] ?? [];
  const seances = seancesDu(jour);
  const choisis = seances.reduce((s, x) => s + x.items.length, 0);
  const p = choisis ? [] : prevus[jour] ?? []; // la séance choisie remplace la part indicative
  const seance = seances.length > 1 ? `${seances.length} séances` : seances[0]?.titre;
  const partiels = planning.partiels.filter(x => x.jour === jour);
  const ecos = planning.ecos.some(x => x.jour === jour);
  const nom = [...partiels.map(x => x.nom), ...(ecos ? ['ECOS'] : [])].join(', ');
  const classes = ['jr', jour === aujourdhui() && 'auj', nom && (partiels.length ? 'part' : 'jecos'), mois ? !jour.startsWith(mois) && 'hors' : Number(jour.slice(5, 7)) % 2 !== Number(aujourdhui().slice(5, 7)) % 2 && 'autre'].filter(Boolean).join(' ');
  return el('button', { type: 'button', class: classes, 'data-j': jour, 'data-c': jour, variables: { 'grid-column': colonne + 1 },
    'aria-label': [dire(jour), nom, seance && `${seance}, ${pluriel(choisis, 'item')}`, f.length && `${f.length} ${f.length > 1 ? 'faits' : 'fait'}`, p.length && `environ ${p.length} à faire`].filter(Boolean).join(', '),
    onclick: () => ouvrirJour(jour, p.length, { ajoute }) },
  el('span', { class: 'hj' }, el('b', {}, Number(jour.slice(8)), (jour.endsWith('-01') || jour === premier) && el('small', {}, ` ${dire(jour, { month: 'short' })}`)),
    f.length > 0 && el('em', { class: 'fa' }, f.length), p.length > 0 && el('em', { class: 'pr' }, p.length)),
  nom ? el('span', { class: 'np' }, el('span', {}, nom)) : el('span', { class: 'pts' }, f.map(x => marque(x.item.module, x.etape, true)), p.map(x => marque(x.m, x.etape))),
  seance && el('span', { class: 'sc' }, el('b', {}, choisis), el('span', {}, ` ${seance}`)));
}

/** La flèche de gauche ne sert qu'à la première semaine affichée : ailleurs, la bande du dessus dit déjà que la période continue. */
function ruban(p, rang, l, premiere) {
  const [a, b] = [Math.max(0, ecart(l, p.debut)), Math.min(6, ecart(l, p.fin))];
  return el('button', { type: 'button', class: `ruban ${p.type}`,
    'aria-label': `${nomType(p.type)}, du ${dire(p.debut)} au ${dire(p.fin)}`, variables: { 'grid-column': `${a + 1}/${b + 2}`, 'grid-row': rang + 2 },
    onclick: () => ouvrirElement(p.type, p) },
  premiere && p.debut < l && icone('avant'), el('span', {}, nomType(p.type)), p.fin > plus(l, 6) && icone('apres'));
}

function rangee(l, rang, contexte) {
  const { b, faits } = contexte;
  const jours = semaineDe(l);
  const periodes = planning.periodes.filter(p => p.debut <= jours[6] && p.fin >= l);
  const ici = l === lundi(aujourdhui());
  const avecSeance = jours.some(j => seancesDu(j).length);
  const but = b.semaines.find(s => s.lundi === l)?.total ?? 0;
  const fait = ici && but ? b.faits : jours.reduce((s, j) => s + (faits[j]?.length ?? 0), 0);
  return el('div', { class: `sema${ici ? ' ici' : ''}${avecSeance ? ' avecsc' : ''}`, variables: { '--k': periodes.length } },
    jours.map((j, i) => caseJour(j, i, contexte)), periodes.map((p, i) => ruban(p, i, l, !rang)),
    el('div', { class: 'ts' }, ici && but ? [el('b', {}, `${fait}/${but}`), el('small', {}, 'cette semaine'), jauge(fait / but, { 'aria-hidden': 'true' }), enPlus(b) && el('small', { class: 'enplus' }, enPlus(b))]
      : but ? [el('b', {}, but), el('small', {}, but > 1 ? 'prévus' : 'prévu')]
        : fait ? [el('b', {}, fait), el('small', {}, fait > 1 ? 'faits' : 'fait')] : null));
}

function semainesVues({ partiel }) {
  const debut = etat.vue === 'mois' ? lundi(`${etat.mois}-01`) : lundi(aujourdhui());
  const dedans = etat.vue === 'mois' ? l => l.slice(0, 7) <= etat.mois : l => l <= partiel.jour;
  const liste = [];
  for (let l = debut; dedans(l); l = plus(l, 7)) liste.push(l);
  return liste;
}

let redessiner = () => {};
/** Après un ajout, le calendrier va au mois concerné ; la page se redessine juste après. */
function ajoute(jour) {
  etat.mois = jour.slice(0, 7);
  redessiner();
}

function avancer(n) {
  etat.mois = plus(`${etat.mois}-15`, n * 30).slice(0, 7);
  redessiner();
}

function calendrier() {
  const b = bilan();
  if (!b.partiel) etat.vue = 'mois';
  const parMois = etat.vue === 'mois';
  const vues = semainesVues(b);
  const contexte = { b, premier: parMois ? null : vues[0], faits: faitsParJour(), prevus: prevusParJour(b), mois: parMois ? etat.mois : null };
  const total = parMois ? Object.entries(contexte.faits).reduce((s, [j, l]) => s + (j.startsWith(etat.mois) ? l.length : 0), 0) : 0;
  const fleche = (n, nom, texte) => el('button', { type: 'button', 'aria-label': texte, 'data-c': nom, disabled: !parMois, onclick: () => avancer(n) }, icone(nom));
  const vue = (cle, texte, attributs = {}) => el('button', { type: 'button', 'data-c': cle, 'aria-pressed': String(etat.vue === cle), ...attributs,
    onclick() { etat.vue = cle; redessiner(); } }, texte);
  const grille = el('div', { class: `grille defile${parMois ? '' : ' suivie'}` }, vues.map((l, rang) => rangee(l, rang, contexte)));
  glisser(grille);
  return [
    el('div', { class: 'tc' },
      el('div', { class: 'fl' }, fleche(-1, 'avant', 'Mois précédent'),
        el('h2', { 'aria-live': 'polite' }, parMois ? dire(`${etat.mois}-15`, { month: 'long', year: 'numeric' }) : 'Jusqu’au partiel'), fleche(1, 'apres', 'Mois suivant')),
      parMois && etat.mois !== ceMois() && el('button', { type: 'button', class: 'retour', onclick() { etat.mois = ceMois(); redessiner(); } }, 'Aujourd’hui'),
      total > 0 && el('p', { class: 'tm' }, `${total} ${total > 1 ? 'faits' : 'fait'} ce mois`),
      el('div', { class: 'onglets vc' }, vue('mois', 'Mois'), vue('partiel', 'Jusqu’au partiel', { disabled: !b.partiel })),
      el('button', { type: 'button', class: 'ajout', 'aria-label': 'Ajouter au planning', onclick: () => ouvrirElement(null, {}, { ajoute }) }, icone('plus'), el('span', {}, 'Ajouter'))),
    el('div', { class: 'jours', 'aria-hidden': 'true' }, [...JOURS, ''].map(j => el('span', {}, j))),
    grille,
    el('p', { class: 'legende' }, el('span', {}, el('i', { class: 'ok' }), 'Tour'),
      aPart(R).length > 0 && el('span', {}, el('i', { class: 'ok dp' }), aPart(R).map(e => e.nom).join(', ')),
      sdds().length > 0 && el('span', {}, el('i', { class: 'ec' }), 'ECOS'), el('span', {}, el('i'), 'Prévu, à titre indicatif'),
      planning.seances.length > 0 && el('span', {}, el('i', { class: 'sci' }), 'Séance choisie'),
      el('span', { class: 'glisse' }, 'Glisse sur plusieurs jours pour ajouter une période.')),
  ];
}

/** À la souris, glisser sur plusieurs jours propose une période. Au doigt, un appui ouvre le jour. */
function glisser(grille) {
  grille.addEventListener('pointerdown', e => {
    const depart = e.target.closest('.jr')?.dataset.j;
    if (!depart || e.pointerType !== 'mouse' || e.button) return;
    let bout = depart;
    const fin = new AbortController();
    const bornes = () => [depart, bout].sort();
    const marquer = actif => {
      const [a, b] = bornes();
      for (const c of grille.querySelectorAll('.jr')) c.classList.toggle('pris', actif && a !== b && c.dataset.j >= a && c.dataset.j <= b);
    };
    addEventListener('pointermove', m => {
      const j = document.elementsFromPoint(m.clientX, m.clientY).find(x => x.classList.contains('jr'))?.dataset.j;
      if (j && j !== bout) { bout = j; marquer(true); }
    }, { signal: fin.signal });
    const finir = garde => {
      fin.abort();
      marquer(false);
      const [debut, dernier] = bornes();
      if (garde && debut !== dernier) ouvrirElement('stage', { debut, fin: dernier }, { ajoute });
    };
    addEventListener('pointerup', () => finir(true), { signal: fin.signal });
    addEventListener('pointercancel', () => finir(false), { signal: fin.signal });
  });
}

export function dessiner() {
  etat.mois ??= ceMois();
  const b = bilan();
  const colonne = el('div', { class: 'colonne' });
  redessiner = () => refaire(colonne, ...calendrier());
  redessiner();
  return el('div', { class: 'planning' }, el('div', { class: 'repere-gauche' }, cartePartiel(b), carteRythme(b, rythmeReel())), colonne);
}
