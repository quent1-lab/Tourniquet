// Cartes de hauteurs inégales : chacune va dans la colonne la plus courte, pour ne pas laisser de trou.
import { el } from '../dom.js';

/** Les colonnes viennent de la grille `parent`. Tout se range à l'affichage et si leur nombre change ; déplier une carte n'en déplace aucune. */
export function enColonnes(parent, cartes) {
  const colonnes = [el('div'), el('div')];
  parent.prepend(...colonnes);
  colonnes[0].append(...cartes);
  let nombre = 0;
  new ResizeObserver(() => {
    const voulu = getComputedStyle(parent).gridTemplateColumns.split(' ').length;
    if (!parent.isConnected || voulu === nombre) return;
    nombre = voulu;
    const places = colonnes.slice(0, nombre);
    colonnes.forEach((colonne, i) => { colonne.hidden = i >= nombre; });
    const hauteurs = cartes.map(carte => carte.offsetHeight); // mesurées avant de déplacer
    const total = places.map(() => 0);
    const rangees = places.map(() => []);
    cartes.forEach((carte, i) => {
      const c = total.indexOf(Math.min(...total));
      rangees[c].push(carte);
      total[c] += hauteurs[i];
    });
    places.forEach((colonne, c) => colonne.append(...rangees[c]));
  }).observe(parent);
  return parent;
}
