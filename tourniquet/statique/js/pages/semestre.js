import { lire } from '../api.js';
import { el, remplir } from '../dom.js';

export const titre = 'Semestre';

const choix = { semestre: null, module: null };

const couleur = m => ({ 'data-ton': m.ton, variables: { '--mh': m.teinte } });
const pluriel = n => `${n} item${n > 1 ? 's' : ''}`;

function ligne(item, lisa) {
  const [principal, ...autres] = item.colleges;
  const nom = item.page_lisa
    ? el('a', {
      target: '_blank', rel: 'noreferrer', title: 'Ouvrir la fiche LISA',
      href: lisa + item.page_lisa.split('/').map(encodeURIComponent).join('/'),
    }, item.libelle)
    : item.libelle;
  return el('li', { class: 'ligne' },
    el('span', { class: 'num' }, item.numero ?? '–'),
    el('div', {}, el('strong', {}, nom),
      principal && el('p', {}, principal, autres.length > 0 && el('span', { class: 'autres' }, `, ${autres.join(', ')}`))));
}

export async function dessiner() {
  const programme = await lire('/programme');
  if (!programme.semestres.length) {
    return el('div', { class: 'entree carte' }, el('h1', {}, 'Programme vide'),
      el('p', { class: 'doux' }, 'Il se remplit depuis le profil d’un compte d’administration.'));
  }
  const page = el('div', { class: 'sem' });
  const montrer = () => {
    const s = programme.semestres.find(x => x.id === choix.semestre) ?? programme.semestres[0];
    const m = s.modules.find(x => x.id === choix.module) ?? s.modules[0];
    const liste = el('select', { 'aria-label': 'Semestre', onchange: e => { choix.semestre = e.target.value; montrer(); } },
      programme.semestres.map(x => el('option', { value: x.id, selected: x === s }, x.nom)));
    remplir(page,
      el('div', { class: 'cote' }, liste, s.modules.map(x =>
        el('button', { class: 'onglet pm', ...couleur(x), 'aria-pressed': String(x === m), onclick: () => { choix.module = x.id; montrer(); } },
          el('strong', {}, x.nom), pluriel(x.items.length)))),
      el('ul', { class: 'liste' }, m?.items.map(i => ligne(i, programme.reglages.lisa))));
  };
  montrer();
  return page;
}
