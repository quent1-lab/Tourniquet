import { blocNotes } from '../composants/blocnotes.js';
import { blocModule, couleur, reperes } from '../composants/module.js';
import { el } from '../dom.js';
import { avancement, commence, moduleCourant, pluriel, pourcent, R, semestres, sessionsFaites, sessionsPrevues, solide, toursFaits } from '../suivi.js';
import { preparer } from './semestre.js';

export const titre = 'Accueil';
export const suivi = true;

function ouvrir(m, options) {
  preparer(m, options);
  location.hash = 'semestre';
}

function carte(m) {
  const faites = sessionsFaites(m);
  const attributs = { type: 'button', onclick: () => ouvrir(m) };
  if (!commence(m) && !faites) {
    return el('button', { ...attributs, class: 'mod neuf pm', ...couleur(m) },
      el('strong', {}, el('i', { class: 'pasti' }), m.nom), el('small', {}, `${pluriel(m.items.length, 'item')}, pas commencé`));
  }
  const x = avancement(m);
  const compter = cle => m.items.filter(i => i.niveau === cle).length;
  const acquis = compter(solide().cle);
  return el('button', { ...attributs, class: 'mod pm', ...couleur(m, { '--tf': `var(--t${Math.min(x.tour, 4)}f)`, // les tours bouclés restent en fond
    ...(x.tour > 1 && { '--tp': `var(--t${Math.min(x.tour - 1, 3)}f)` }) }) },
    el('span', {}, el('strong', {}, m.nom), el('small', {}, x.fini ? 'Terminé' : x.boucles && !x.faits ? toursFaits(x.boucles) : `Tour ${x.tour}, ${x.faits}/${x.nombre}`)),
    reperes(m),
    el('span', { class: 'pcts' }, R.etapes.map(e => el('span', {}, el('b', {}, `${pourcent(m, e.cle)} %`), e.nom)),
      el('span', { class: 'ann' }, el('b', {}, `${faites}/${sessionsPrevues()}`), 'Annales')),
    el('span', {},
      el('span', { class: 'rep' }, R.niveaux.map(n => el('i', { variables: { '--n': n.couleur, flex: compter(n.cle) } })),
        el('i', { variables: { flex: compter(null) } })),
      el('small', {}, `${acquis} ${solide().nom.toLowerCase()}`)));
}

export function dessiner() {
  const m = moduleCourant();
  const ordre = [...semestres].sort((a, b) => (b === m.semestre) - (a === m.semestre)); // le semestre en cours d'abord
  return el('div', { class: 'acc' },
    el('div', { class: 'cal' }, blocModule(m, i => ouvrir(m, i ? { item: i } : { filtre: 'reste' })), blocNotes()),
    el('div', { class: 'defile' }, ordre.map(s => el('section', {}, el('h2', {}, s.nom), s.modules.map(carte)))));
}
