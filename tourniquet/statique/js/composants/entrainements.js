// Les notes d'entraînement d'un module : leur suite dans le temps, et les SDD à reprendre.
import { el, large, remplir, svg } from '../dom.js';
import { nombre, pluriel, quand, R, regle, solide } from '../suivi.js';

const DERNIERES = 15; // au-delà, les points se touchent : le reste se montre à la demande
const A_REPRENDRE = 3;
const [LARGEUR, GAUCHE, DROITE, HAUT, BAS] = [318, 26, 310, 14, 110];

/** Toutes les notes du module, par date ; celles d'un entraînement sans date d'abord. */
function notesDe(m) {
  const etapes = regle(m).etapes.filter(e => e.notee);
  return m.items.flatMap(i => etapes.flatMap(e => Object.entries(i.notes[e.cle] ?? {}).map(([tour, n]) =>
    ({ i, tour: Number(tour), jour: i.faits[e.cle][tour - 1] ?? '', note: n.note, part: n.note / n.bareme }))))
    .sort((a, b) => a.jour.localeCompare(b.jour) || a.tour - b.tour);
}

function courbe(notes) {
  const y = part => BAS - part * (BAS - HAUT);
  const pas = (DROITE - GAUCHE - 16) / Math.max(notes.length - 1, 1);
  const points = notes.map((n, k) => [notes.length === 1 ? (GAUCHE + DROITE) / 2 : GAUCHE + 8 + k * pas, y(n.part)].map(z => Math.round(z * 10) / 10));
  const bouts = [...new Set([0, notes.length - 1])];
  const jour = n => (n.jour ? quand(`${n.jour}T12:00`) : 'Sans date');
  return svg('svg', { class: 'temps', viewBox: `0 0 ${LARGEUR} 134`, role: 'img',
    'aria-label': `Notes dans l’ordre des dates : ${notes.map(n => nombre(n.note)).join(', ')}` },
  [0, .5, 1].flatMap(part => [
    svg('line', { x1: GAUCHE, x2: DROITE, y1: y(part), y2: y(part) }),
    svg('text', { x: 0, y: y(part) + 4 }, nombre(part * R.bareme))]),
  svg('polyline', { points: points.map(p => p.join()).join(' ') }),
  points.map(([cx, cy]) => svg('circle', { cx, cy, r: pas < 12 && notes.length > 1 ? 2.5 : 5 })),
  bouts.map(k => svg('text', { class: 'val', x: points[k][0], y: points[k][1] - 10 }, nombre(notes[k].note))),
  bouts.map(k => svg('text', { class: notes.length === 1 ? 'seul' : k ? 'fin' : '', x: notes.length === 1 ? points[0][0] : k ? DROITE : GAUCHE, y: 131 }, jour(notes[k]))));
}

/** La dernière note de chaque SDD, les plus basses d'abord. Une SDD dite acquise n'est plus à reprendre. */
function aReprendre(notes) {
  const dernieres = new Map([...notes].sort((a, b) => a.tour - b.tour).map(n => [n.i, n]));
  return [...dernieres.values()].filter(n => n.i.niveau !== solide().cle).sort((a, b) => a.part - b.part).slice(0, A_REPRENDRE);
}

/** `aller(sdd)` mène à une SDD de la liste. L'évènement `maj` accorde la boîte aux notes du moment. */
export function entrainements(m, aller) {
  const zone = el('div', { class: 'defile' });
  const compte = el('span');
  const titre = ['Entraînements ', compte];
  let toutes = false;

  function dessiner() {
    const notes = notesDe(m);
    const trop = notes.length > DERNIERES;
    const reprendre = aReprendre(notes);
    compte.textContent = trop && !toutes ? `${DERNIERES} dernières notes` : notes.length ? pluriel(notes.length, 'note') : '';
    remplir(zone, notes.length ? courbe(toutes ? notes : notes.slice(-DERNIERES))
      : el('p', { class: 'aide' }, 'Pas encore de note. Le site te la propose quand tu coches un entraînement.'),
    trop && el('button', { type: 'button', class: 'lien', onclick() { toutes = !toutes; dessiner(); } },
      toutes ? `Voir les ${DERNIERES} dernières` : `Voir les ${notes.length} notes`),
    reprendre.length > 0 && el('h3', {}, 'À reprendre'),
    reprendre.map(({ i, note }) => el('button', { type: 'button', class: 'repr', 'aria-label': `SDD ${i.numero}, ${i.libelle}, ${nombre(note)}`, onclick: () => aller(i) },
      el('b', {}, i.numero), el('span', {}, i.libelle), el('b', {}, nombre(note)))));
  }

  dessiner();
  // Toujours ouvert sur PC, replié sur téléphone, comme les annales.
  const boite = large()
    ? el('section', { class: 'annales entrainements' }, el('div', { class: 'tete' }, titre), zone)
    : el('details', { class: 'annales entrainements' }, el('summary', { class: 'tete' }, titre), zone);
  boite.addEventListener('maj', dessiner);
  return boite;
}
