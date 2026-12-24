import { evaluer, retirer, valider } from '../actions.js';
import { annales } from '../composants/annales.js';
import { barre } from '../composants/barre.js';
import { ouvrirDetail } from '../composants/detail.js';
import { ligneItem, peindre } from '../composants/item.js';
import { selection } from '../composants/lot.js';
import { bandeau, blocModule, couleur, majModule, ton } from '../composants/module.js';
import { $, el, large, remplir } from '../dom.js';
import { avancement, correspond, court, fois, fragile, moduleCourant, modules, R, semestres, total, tours } from '../suivi.js';

export const titre = 'Semestre';
export const suivi = true;

const choix = { module: null, filtre: 'tous', recherche: '', viser: null };
let oeil;

/** Prépare la page avant d'y aller : un module, un de ses items, ou ceux qui restent à finir. */
export function preparer(module, { item = null, filtre = 'tous' } = {}) {
  Object.assign(choix, { module: module.id, filtre, recherche: '', viser: item });
}

export function dessiner() {
  const m = modules.find(x => x.id === choix.module) ?? moduleCourant();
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
      : el('p', { class: 'rien' }, choix.recherche ? 'Aucun item ne correspond à cette recherche.'
        : choix.filtre === 'neuf' ? 'Tu as ouvert tous les items de ce module.' : 'Rien ici pour le moment.'));
    majPuces();
    lot.peindre();
    liste.scrollTop = 0;
  }
  function apres(i, tourAvant) {
    peindre(i);
    majModule(m, agir, tourAvant);
    majPuces();
  }

  const gestes = {
    evaluer(i, cle) { evaluer(i, cle); apres(i); },
    detail(i, versRemarque) { ouvrirDetail(i, tourAvant => apres(i, tourAvant), versRemarque); },
    valider(i, etape) {
      if (fois(i, etape) >= R.passages) return;
      const tourModule = avancement(m).tour;
      const avant = tours(i);
      valider(i, etape);
      navigator.vibrate?.(8);
      const ligne = $(`.item[data-id="${i.id}"]`, liste);
      const annuler = () => {
        retirer(i, etape);
        if (!$(`.item[data-id="${i.id}"]`, liste)) majListe();
        apres(i);
      };
      apres(i, tourModule);
      const nom = `Item ${i.numero ?? i.libelle}`;
      if (tours(i) === avant) {
        barre(`${nom} : ${R.etapes.find(e => e.cle === etape).nom}, tour ${fois(i, etape)}`, annuler);
        return;
      }
      const suivant = avancement(m).tour;
      const boucle = avancement(m).fini || suivant > tourModule;
      if (ligne) balayer(ligne, tours(i));
      barre(boucle ? `Tour ${tourModule} bouclé sur tout le ${m.nom.toLowerCase()} ! ${nom}, tu le sens comment ?`
        : `${nom}, tour ${tours(i)} bouclé. Tu le sens comment ?`, annuler,
      R.niveaux.map(n => ({ ...n, choisir() { evaluer(i, n.cle); apres(i); } })));
      if (choix.filtre === 'reste' && ligne) setTimeout(() => sortir(i, ligne, boucle), 1100);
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

  const champ = el('input', { class: 'cherche', type: 'search', placeholder: 'Numéro, mot, collège', 'aria-label': 'Rechercher un item',
    value: choix.recherche, oninput(e) { choix.recherche = e.target.value; majListe(); } });
  const lot = selection({ items: m.items, liste, vus: visibles,
    debut: () => large() || outils.scrollIntoView({ block: 'start', behavior: 'smooth' }) });
  const outils = el('div', { class: 'outils' }, champ, lot.bouton, puces);
  const mini = bandeau(m);
  const bloc = blocModule(m, agir);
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
    el('div', { class: 'sem' },
      el('div', { class: 'cote pm', ...couleur(m) },
        el('div', { class: 'choix' },
          el('select', { id: 'csem', 'aria-label': 'Semestre', onchange: e => aller(semestres.find(s => s.id === e.target.value).modules[0]) },
            semestres.filter(s => s.modules.length).map(s => el('option', { value: s.id, selected: s === m.semestre }, s.nom))),
          el('div', { class: 'onglets' }, m.semestre.modules.map(x => el('button', { type: 'button', class: 'pm', ...couleur(x),
            'aria-pressed': String(x === m), 'aria-label': x.nom, onclick: () => aller(x) }, court(x))))),
        bloc, annales(m)),
      el('div', { class: 'colonne' }, outils, liste)), lot.panneau);
}

function balayer(ligne, tour) {
  ligne.classList.remove('boucle', 'ton1', 'ton2', 'ton3', 'ton4');
  void ligne.offsetWidth; // relance l'animation
  ligne.classList.add('boucle', ton(tour));
  setTimeout(() => ligne.classList.remove('boucle'), 720);
}
