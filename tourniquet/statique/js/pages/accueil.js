import { evaluer } from '../actions.js';
import { blocNotes } from '../composants/blocnotes.js';
import { compteSeance, nomsEtapes } from '../composants/calendrier.js';
import { detailOuvert, ouvrirDetail } from '../composants/detail.js';
import { validerEtape } from '../composants/gestes.js';
import { ligneItem, peindre } from '../composants/item.js';
import { blocModule, couleur, majModule, reperes } from '../composants/module.js';
import { carteSemaine, jourCourt } from '../composants/semaine.js';
import { $, el } from '../dom.js';
import { aFaireDabord, cible, moduleCourant, reste, seancesDu, semestreCourant, taches } from '../objectifs.js';
import { aujourdhui, avancement, commence, manqueAPart, pluriel, pourcent, R, sessionsFaites, sessionsPrevues, solide, toursFaits } from '../suivi.js';
import { preparer } from './semestre.js';

export const titre = 'Accueil';
export const suivi = true;

const PROPOSES = 4;
const REPIT = 1500; // le temps de voir le tour se boucler avant qu'un autre item prenne la place

function ouvrir(m, options) {
  preparer(m, options);
  location.hash = 'semestre';
}

/** Ce qui manque pour le partiel ; sans partiel, où en est la maîtrise. */
function bout(m) {
  const partiel = cible(m);
  if (partiel) {
    const n = reste(m);
    return el('span', { class: 'vise' }, el('b', {}, n ? `${n} à faire` : 'Prêt'), el('small', {}, n ? `d’ici le ${jourCourt(partiel.jour)}` : 'pour le partiel'));
  }
  const compter = cle => m.items.filter(i => i.niveau === cle).length;
  return el('span', {},
    el('span', { class: 'rep' }, R.niveaux.map(n => el('i', { variables: { '--n': n.couleur, flex: compter(n.cle) } })),
      el('i', { variables: { flex: compter(null) } })),
    el('small', {}, `${compter(solide().cle)} ${solide().nom.toLowerCase()}`));
}

function carte(m) {
  const faites = sessionsFaites(m);
  const attributs = { type: 'button', onclick: () => ouvrir(m) };
  if (!commence(m) && !faites && !cible(m)) {
    return el('button', { ...attributs, class: 'mod neuf pm', ...couleur(m) },
      el('strong', {}, el('i', { class: 'pasti' }), m.nom), el('small', {}, `${pluriel(m.items.length, 'item')}, pas commencé`));
  }
  const x = avancement(m);
  return el('button', { ...attributs, class: 'mod pm', ...couleur(m, { '--tf': `var(--t${Math.min(x.tour, 4)}f)`, // les tours bouclés restent en fond
    ...(x.tour > 1 && { '--tp': `var(--t${Math.min(x.tour - 1, 3)}f)` }) }) },
    el('span', {}, el('strong', {}, m.nom), el('small', {}, x.fini ? 'Terminé' : x.bout ? `Encore ${manqueAPart(m)}` : x.boucles && !x.faits ? toursFaits(x.boucles) : `Tour ${x.tour}, ${x.faits}/${x.nombre}`)),
    reperes(m),
    el('span', { class: 'pcts' }, R.etapes.map(e => el('span', {}, el('b', {}, `${pourcent(m, e.cle)} %`), e.nom)),
      el('span', { class: 'ann' }, el('b', {}, `${faites}/${sessionsPrevues()}`), 'Annales')),
    bout(m));
}

const carteModules = s => el('section', { class: 'lesmods' },
  el('div', { class: 'titre' }, el('h2', {}, s.nom), el('a', { class: 'lien', href: '#semestre' }, 'Autres semestres')), s.modules.map(carte));

export function dessiner() {
  const m = moduleCourant();
  const s = semestreCourant();
  const reprendre = i => ouvrir(m, i ? { item: i } : { filtre: 'reste' });
  let proposes = [];
  let plusTard;

  function apres(i, tourAvant) {
    peindre(i);
    majModule(m, reprendre, i.module === m ? tourAvant : 0);
    $('.semaine', page).replaceWith(carteSemaine());
    $('.lesmods', page).replaceWith(carteModules(s));
    for (const maj of bilans) maj();
    clearTimeout(plusTard);
    plusTard = setTimeout(renouveler, REPIT);
  }

  const gestes = {
    evaluer(i, cle) { evaluer(i, cle); apres(i); },
    detail(i, versRemarque) { ouvrirDetail(i, tourAvant => apres(i, tourAvant), versRemarque); },
    valider(i, etape) { validerEtape(i, etape, { ligne: $(`.item[data-id="${i.id}"]`, page), apres: tourAvant => apres(i, tourAvant) }); },
  };

  function proposer() {
    proposes = aFaireDabord(PROPOSES).map(i => ({ i, reste: taches(i).length }));
    idees.hidden = !proposes.length;
    idees.replaceChildren(el('h2', {}, 'À faire d’abord'), el('p', { class: 'aide' }, 'Une proposition : fais-en d’autres si tu préfères.'),
      ...proposes.map(({ i }) => el('div', { class: 'pm', ...couleur(i.module) }, ligneItem(i, gestes, true))));
  }
  /** Un item dont le tour est bouclé laisse sa place ; un item entamé la garde. */
  function renouveler() {
    if (!idees.isConnected || detailOuvert() || proposes.every(x => taches(x.i).length === x.reste)) return;
    const clavier = idees.contains(document.activeElement);
    proposer();
    if (clavier) $('.et:enabled', idees)?.focus({ preventScroll: true });
  }

  /** Les étapes prévues ressortent sur la ligne ; les autres restent utilisables. */
  function entourer(x, ligne) {
    ligne.querySelectorAll('.et').forEach((b, rang) => b.classList.toggle('prevue', x.etapes.includes(R.etapes[rang].cle)));
    return ligne;
  }
  /** La séance du jour prend la place des propositions. Un item prévu deux fois ne s'affiche qu'une fois. */
  function carteSeance(x, dejaVus) {
    const aide = el('p', { class: 'aide', 'aria-live': 'polite' });
    bilans.push(() => { aide.textContent = `${compteSeance(x)}${x.par_assistant ? '. Préparée avec ton assistant.' : ''}`; });
    bilans.at(-1)();
    const lignes = x.items.filter(i => !dejaVus.has(i) && dejaVus.add(i));
    return el('section', { class: 'seance' }, el('h2', {}, `Prévu aujourd’hui : ${x.titre}`),
      el('div', { class: 'afaire' }, nomsEtapes(x).map(nom => el('b', {}, nom)), aide),
      lignes.map(i => el('div', { class: 'pm', ...couleur(i.module) }, entourer(x, ligneItem(i, gestes, true)))));
  }

  const bilans = [];
  const vus = new Set();
  const seances = seancesDu(aujourdhui()).map(x => carteSeance(x, vus));
  const idees = el('section', { class: 'idees' });
  if (!seances.length) proposer();
  const page = el('div', { class: 'acc' },
    el('div', { class: 'cal' }, blocModule(m, reprendre), blocNotes()),
    el('div', { class: 'defile' }, seances, carteSemaine(), carteModules(s), !seances.length && idees));
  return page;
}
