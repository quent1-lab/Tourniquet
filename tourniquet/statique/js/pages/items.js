import { couleur } from '../composants/module.js';
import { el, remplir } from '../dom.js';
import { college, correspond, court, fois, modules, niveau, R, semestres, total, tours } from '../suivi.js';
import { preparer } from './semestre.js';

export const titre = 'Items';
export const suivi = true;

const filtre = { recherche: '', semestre: '', college: '', niveau: '', tri: '' };
const TRIS = {
  numero: ['Par numéro', (a, b) => (a.numero ?? Infinity) - (b.numero ?? Infinity) || 0],
  moins: ['Les moins avancés', (a, b) => total(a) - total(b)],
  plus: ['Les plus avancés', (a, b) => total(b) - total(a)],
};

function ligne(i) {
  const n = niveau(i.niveau);
  return el('button', { type: 'button', class: `li pm${tours(i) >= R.passages ? ' f' : ''}`, ...couleur(i.module), onclick() {
    preparer(i.module, { item: i });
    location.hash = 'semestre';
  } },
  el('span', { class: 'num' }, i.numero ?? '?'),
  el('span', {}, el('strong', {}, i.libelle), el('small', {}, college(i))),
  el('span', { class: 'pas', title: i.module.nom }, court(i.module)),
  el('span', { class: 'js', variables: { '--ne': R.etapes.length } }, R.etapes.map(e => el('span', {}, e.nom,
    el('span', { class: 'jauge' }, Array.from({ length: R.passages }, (_, p) => el('b', { class: p < fois(i, e.cle) && 'ok' })))))),
  el('span', { class: 'nivtxt', variables: n ? { '--n': n.couleur } : {} }, n?.nom ?? ''));
}

export function dessiner() {
  const tous = modules.flatMap(m => m.items);
  const lignes = new Map(); // une ligne ne se construit qu'une fois : la recherche reste fluide
  const liste = el('div', { id: 'tous', class: 'defile' });
  function majListe() {
    const vus = tous.filter(i => (!filtre.semestre || i.module.semestre.id === filtre.semestre)
      && (!filtre.college || college(i) === filtre.college) && (!filtre.niveau || i.niveau === filtre.niveau)
      && correspond(i, filtre.recherche));
    if (filtre.tri) vus.sort(TRIS[filtre.tri][1]);
    remplir(liste, vus.length ? vus.map(i => lignes.get(i) ?? lignes.set(i, ligne(i)).get(i))
      : el('p', { class: 'rien' }, 'Aucun item ne correspond.'));
    liste.scrollTop = 0;
  }
  const menu = (cle, nom, options) => el('select', { 'aria-label': nom, onchange(e) { filtre[cle] = e.target.value; majListe(); } },
    el('option', { value: '' }, nom), options.map(([v, t]) => el('option', { value: v, selected: filtre[cle] === v }, t)));
  const colleges = [...new Set(tous.map(college))].sort((a, b) => a.localeCompare(b, 'fr'));
  majListe();
  return el('div', { class: 'colonne' },
    el('div', { class: 'outils' },
      el('input', { class: 'cherche', type: 'search', placeholder: 'Numéro, mot, collège', 'aria-label': 'Rechercher un item',
        value: filtre.recherche, oninput(e) { filtre.recherche = e.target.value; majListe(); } }),
      menu('semestre', 'Tous les semestres', semestres.map(s => [s.id, s.nom])),
      menu('college', 'Tous les collèges', colleges.map(c => [c, c])),
      menu('niveau', 'Toute maîtrise', R.niveaux.map(n => [n.cle, n.nom])),
      menu('tri', 'Ordre du programme', Object.entries(TRIS).map(([cle, [nom]]) => [cle, nom]))),
    liste);
}
