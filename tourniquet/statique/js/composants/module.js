// Le bloc coloré du module, qui fonce à chaque tour bouclé, et ses repères : un trait par item ou par SDD.
import { $, el, icone, remplir } from '../dom.js';
import { action, avancement, etapesDuJour, phrase, pluriel, regle, toursFaits } from '../suivi.js';

export const couleur = (m, variables = {}) => ({ 'data-ton': m.ton, variables: { '--mh': m.teinte, ...variables } });
/** Classe du ton d'un tour ; au-delà de quatre tours, le plus foncé. */
export const ton = tour => `ton${Math.min(tour, 4)}`;

export function reperes(m) {
  const x = avancement(m);
  return el('div', { class: 'reperes', 'aria-hidden': 'true' },
    m.items.map(i => el('i', { 'data-r': i.id, variables: { '--h': x.part(i) } })));
}

function contenu(m, agir) {
  const x = avancement(m);
  const [titre, suite] = phrase(m);
  const a = action(m);
  const n = etapesDuJour(m);
  return [
    el('div', { class: 'ligne1' }, el('span', {}, m.nom),
      el('span', {}, n ? `${pluriel(n, 'étape')} aujourd’hui` : x.bout ? toursFaits(regle(m).passages) : `Tour ${x.tour} sur ${regle(m).passages}`)),
    el('p', { class: 'gros', 'aria-live': 'polite' }, titre),
    el('p', {}, suite),
    reperes(m),
    a && el('button', { type: 'button', class: 'agir', onclick: () => agir(a.item) }, el('span', {}, a.texte), icone('aller')),
  ];
}

export function blocModule(m, agir) {
  return el('div', { class: `module pm ${ton(avancement(m).tour)}`, ...couleur(m) }, contenu(m, agir));
}

/** Bandeau du téléphone, quand le bloc est sorti de l'écran. */
export const bandeau = m =>
  el('div', { class: `mini pm ${ton(avancement(m).tour)}`, ...couleur(m) }, el('span', {}, phrase(m)[0]), reperes(m));

/** Met à jour le bloc sans le refaire, pour que les repères montent ; un tour bouclé lance l'onde. */
export function majModule(m, agir, tourAvant = 0) {
  const bloc = $('.module');
  if (!bloc) return;
  const x = avancement(m);
  const monte = tourAvant > 0 && tourAvant < x.tour;
  const anciens = $('.reperes', bloc);
  const neuf = el('div', {}, contenu(m, agir));
  if (!monte && anciens) {
    for (const i of m.items) {
      for (const r of document.querySelectorAll(`[data-r="${i.id}"]`)) r.style.setProperty('--h', x.part(i));
    }
    $('.reperes', neuf).replaceWith(anciens);
  }
  remplir(bloc, ...neuf.childNodes);
  if (monte) {
    const onde = el('span', { class: `onde ${ton(x.tour)}`, variables: { background: 'var(--ton)' } });
    bloc.append(onde);
    setTimeout(() => onde.remove(), 520);
  }
  bloc.className = `module pm ${ton(x.tour)}`;
  const mini = $('.mini');
  if (mini) {
    mini.className = `mini pm ${ton(x.tour)}${mini.classList.contains('vu') ? ' vu' : ''}`;
    $('span', mini).textContent = phrase(m)[0];
    if (monte) $('.reperes', mini).replaceWith(reperes(m));
  }
}
