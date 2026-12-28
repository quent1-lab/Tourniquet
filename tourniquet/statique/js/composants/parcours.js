// L'écran d'un module et de sa liste : les items par semestre, les SDD par année.
import { evaluer } from '../actions.js';
import { $, el, large, remplir } from '../dom.js';
import { avancement, correspond, court, fragile, total, tours } from '../suivi.js';
import { ouvrirDetail } from './detail.js';
import { validerEtape } from './gestes.js';
import { ligneItem, peindre } from './item.js';
import { selection } from './lot.js';
import { bandeau, blocModule, couleur, majModule } from './module.js';

/** `groupes()` : semestres ou années, avec leurs modules ; `courant()` : le module montré d'abord ;
    `suite(module, aller)` : ce qui suit le bloc du module ; il reçoit `maj` après chaque geste. */
export function creerParcours({ groupes, courant, nomGroupe, cherche, classe = '', suite = () => null }) {
  const choix = { module: null, filtre: 'tous', recherche: '', viser: null };
  let oeil;

  /** Prépare la page avant d'y aller : un module, un de ses items, ou ceux qui restent à finir. */
  function preparer(module, { item = null, filtre = 'tous' } = {}) {
    Object.assign(choix, { module: module.id, filtre, recherche: '', viser: item });
  }

  function dessiner() {
    const m = groupes().flatMap(g => g.modules).find(x => x.id === choix.module) ?? courant();
    const mot = m.sdd ? 'une SDD' : 'un item';
    for (const i of m.items) i.module = m; // une SDD partagée prend la couleur du module d'où on la regarde
    choix.module = m.id;
    const liste = el('div', { id: 'liste', class: 'defile pm', ...couleur(m) });
    const puces = el('span', { id: 'puces', variables: { display: 'contents' } });

    const filtres = () => {
      const x = avancement(m);
      return {
        tous: ['Tous', () => true],
        reste: ['À finir', i => tours(i) < x.tour],
        neuf: ['Jamais vus', i => !total(i)],
        fragile: [fragile().nom, i => i.niveau === fragile().cle],
      };
    };
    function majPuces() {
      remplir(puces, Object.entries(filtres()).map(([cle, [nom, garde]]) =>
        el('button', { type: 'button', class: 'puce', 'data-f': cle, 'aria-pressed': String(choix.filtre === cle), onclick() {
          choix.filtre = cle;
          majListe();
          $(`[data-f=${cle}]`, puces).focus();
        } }, nom, el('b', {}, m.items.filter(garde).length))));
    }
    const visibles = () => m.items.filter(i => filtres()[choix.filtre][1](i) && correspond(i, choix.recherche));
    function majListe() {
      const vus = visibles();
      remplir(liste, vus.length ? vus.map(i => ligneItem(i, gestes))
        : el('p', { class: 'rien' }, choix.recherche ? `Auc${mot} ne correspond à cette recherche.`
          : choix.filtre === 'neuf' ? `Tu as ouvert ${m.sdd ? 'toutes les SDD' : 'tous les items'} de ce module.` : 'Rien ici pour le moment.'));
      majPuces();
      lot.peindre();
      liste.scrollTop = 0;
    }
    function apres(i, tourAvant) {
      peindre(i);
      majModule(m, agir, tourAvant);
      majPuces();
      dessous?.dispatchEvent(new Event('maj'));
    }

    const gestes = {
      evaluer(i, cle) { evaluer(i, cle); apres(i); },
      detail(i, versRemarque) { ouvrirDetail(i, tourAvant => apres(i, tourAvant), versRemarque); },
      valider(i, etape) {
        const ligne = $(`.item[data-id="${i.id}"]`, liste);
        const fait = validerEtape(i, etape, { ligne, apres: tourAvant => apres(i, tourAvant),
          annule() { if (!$(`.item[data-id="${i.id}"]`, liste)) majListe(); } });
        if (fait && choix.filtre === 'reste' && ligne) setTimeout(() => sortir(i, ligne, fait.boucle), 1100);
      },
    };

    /** Dans « À finir », l'item bouclé quitte la liste une fois l'animation vue. */
    function sortir(i, ligne, boucle) {
      if (choix.filtre !== 'reste' || !ligne.isConnected) return;
      if (boucle) { choix.filtre = 'tous'; majListe(); return; }
      if (filtres().reste[1](i)) return;
      ligne.animate([{ height: `${ligne.offsetHeight}px`, opacity: 1 }, { height: 0, opacity: 0, marginBottom: 0, paddingBlock: 0 }],
        { duration: 220, easing: 'ease-in' }).onfinish = () => ligne.remove();
    }

    function viser(i) {
      const ligne = $(`.item[data-id="${i.id}"]`, liste);
      if (!ligne) return;
      ligne.scrollIntoView({ block: 'center' });
      ligne.classList.add('repere');
      setTimeout(() => ligne.classList.remove('repere'), 1600);
    }
    function agir(i) {
      choix.recherche = '';
      champ.value = '';
      choix.filtre = i ? 'tous' : 'reste';
      majListe();
      if (i) viser(i); else outils.scrollIntoView({ block: 'start', behavior: 'smooth' });
    }
    function aller(module) {
      preparer(module);
      dispatchEvent(new Event('redessiner'));
    }

    const champ = el('input', { class: 'cherche', type: 'search', placeholder: cherche, 'aria-label': `Rechercher ${mot}`,
      value: choix.recherche, oninput(e) { choix.recherche = e.target.value; majListe(); } });
    const barreModules = el('div', { class: 'choix' },
      el('select', { 'aria-label': nomGroupe, onchange(e) {
        const { modules } = groupes().find(g => g.id === e.target.value);
        aller(modules.find(x => x.items.length) ?? modules[0]);
      } }, groupes().map(g => el('option', { value: g.id, selected: g === m.semestre }, g.nom))),
      el('div', { class: 'onglets' }, m.semestre.modules.map(x => el('button', { type: 'button', class: 'pm', ...couleur(x),
        disabled: Boolean(x.sdd) && !x.items.length, 'aria-pressed': String(x === m && (!x.sdd || x.items.length > 0)), 'aria-label': x.nom, onclick: () => aller(x) }, court(x)))));
    if (m.sdd && !m.items.length) {
      oeil?.disconnect();
      return el('div', { class: `sem ${classe}` }, el('div', { class: 'cote' }, barreModules,
        el('div', { class: 'carte' }, el('h2', {}, 'Pas encore de SDD'), el('p', { class: 'aide' }, `Les listes de ${m.semestre.nom} seront ajoutées plus tard.`))));
    }
    const lot = selection({ items: m.items, liste, vus: visibles,
      debut: () => large() || outils.scrollIntoView({ block: 'start', behavior: 'smooth' }) });
    const outils = el('div', { class: 'outils' }, champ, lot.bouton, puces);
    const mini = bandeau(m);
    const bloc = blocModule(m, agir);
    const dessous = suite(m, agir);
    majListe();

    oeil?.disconnect();
    oeil = new IntersectionObserver(([e]) => mini.classList.toggle('vu', !e.isIntersecting && e.boundingClientRect.top < 0));
    oeil.observe(bloc);
    if (choix.viser) {
      const cible = choix.viser;
      choix.viser = null;
      requestAnimationFrame(() => viser(cible));
    }
    return el('div', { variables: { display: 'contents' } }, mini,
      el('div', { class: `sem ${classe}` },
        el('div', { class: 'cote pm', ...couleur(m) },
          barreModules, bloc, dessous),
        el('div', { class: 'colonne' }, outils, liste)), lot.panneau);
  }
  return { preparer, dessiner };
}
