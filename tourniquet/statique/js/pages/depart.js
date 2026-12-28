// « Tu en es où ? » : les tours faits avant le site, par semestre, module ou étape. S'impose à la première
// connexion, jusqu'à une réponse ou « Je pars de zéro » ; se rouvre ensuite depuis le profil.
import { commencer, completer } from '../actions.js';
import { barre } from '../composants/barre.js';
import { annoncer } from '../composants/lot.js';
import { couleur } from '../composants/module.js';
import { choixNiveau, choixTours, commun, indique, lien, partout, refaire, rien } from '../composants/tours.js';
import { el } from '../dom.js';
import { aPart, court, modules, pluriel, R, semestres } from '../suivi.js';

export const titre = 'Tu en es où ?';
export const suivi = true;

let saisie = null; // gardée si la page se redessine
export const preparer = () => { saisie = null; };

export function dessiner({ etat }) {
  const premiere = !etat.compte.depart;
  if (saisie?.compte !== etat.compte) saisie = { compte: etat.compte, vise: {}, niveaux: {}, ouverts: new Set() };
  const { vise, niveaux, ouverts } = saisie;
  for (const m of modules) vise[m.id] ??= rien();
  const page = el('div', { class: 'dep' });

  const change = f => valeur => { f(valeur); peindre(); };
  const deplier = (id, texte) => lien(ouverts.has(id) ? 'Réduire' : texte, `ouvre|${id}`, () => {
    if (!ouverts.delete(id)) ouverts.add(id);
    peindre();
  }, { 'aria-expanded': String(ouverts.has(id)) });

  function blocModule(m) {
    return el('div', { class: 'dmod' },
      el('div', { class: 'dl' },
        el('strong', { class: 'pm', ...couleur(m) }, el('i', { class: 'pasti' }), m.nom, el('small', {}, pluriel(m.items.length, 'item'))),
        choixTours(commun([vise[m.id]]), { nom: m.nom, choisir: change(n => { Object.assign(vise[m.id], partout(n)); }) })),
      R.etapes.length > 1 && deplier(m.id, 'Régler par étape'),
      ouverts.has(m.id) && el('div', { class: 'det3' }, R.etapes.map(({ cle, nom, passages }) => el('div', { class: 'dl et1' }, el('span', {}, nom),
        choixTours(vise[m.id][cle], { max: passages, nom: `${nom}, ${m.nom}`, choisir: change(n => { vise[m.id][cle] = n; }) })))));
  }

  function blocSemestre(s) {
    const L = s.modules.filter(m => m.items.length);
    return el('section', { class: 'dsem' },
      el('div', { class: 'dl' },
        el('h2', {}, s.nom, el('small', {}, `${L.map(court).join(', ')} · ${pluriel(L.reduce((n, m) => n + m.items.length, 0), 'item')}`)),
        choixTours(commun(L.map(m => vise[m.id])), { nom: s.nom, choisir: change(n => L.forEach(m => { Object.assign(vise[m.id], partout(n)); })) })),
      deplier(s.id, 'Régler par module'),
      ouverts.has(s.id) && L.map(blocModule),
      L.some(m => indique(vise[m.id])) && choixNiveau(niveaux[s.id], s.nom, change(n => { niveaux[s.id] = n; })));
  }

  async function finir(e, cibles) {
    const bouton = e.currentTarget;
    bouton.disabled = true;
    try {
      const ident = cibles.length ? await completer(cibles) : null;
      if (premiere) await commencer();
      etat.compte.depart = true;
      saisie = null;
      history.replaceState(null, '', premiere ? '#accueil' : '#profil');
      dispatchEvent(new CustomEvent('redessiner', { detail: {} }));
      if (cibles.length) annoncer('Avancement enregistré', ident);
    } catch (erreur) {
      bouton.disabled = false;
      barre(`Pas enregistré. ${erreur.message}`);
    }
  }

  function peindre() {
    const faits = modules.filter(m => m.items.length && indique(vise[m.id]));
    const cibles = () => faits.map(m => ({ items: m.items.map(i => i.id), etapes: vise[m.id], niveau: niveaux[m.semestre.id] ?? null }));
    refaire(page,
      el('h1', {}, titre),
      el('p', {}, 'Indique les tours que tu as déjà faits, pour ne pas partir de zéro. Tu pourras corriger item par item ensuite, ',
        premiere ? 'et revenir ici depuis ton profil.' : 'et rien de ce que tu as déjà coché ne sera retiré.',
        aPart(R).length > 0 && ` À part des tours, les ${aPart(R).map(e => e.nom).join(' et ')} se règlent module par module.`),
      semestres.filter(s => s.modules.some(m => m.items.length)).map(blocSemestre),
      el('div', { class: 'pied' },
        el('span', { 'aria-live': 'polite' }, faits.length
          ? `${pluriel(faits.length, 'module')}, ${pluriel(faits.reduce((n, m) => n + m.items.length, 0), 'item')}` : 'Rien d’indiqué'),
        el('span', { class: 'bout' },
          lien(!premiere ? 'Retour au profil' : faits.length ? 'Passer' : 'Je pars de zéro', 'passer', e => finir(e, [])),
          el('button', { type: 'button', class: 'val', 'data-c': 'val', disabled: !faits.length, onclick: e => finir(e, cibles()) }, 'Enregistrer'))));
  }
  peindre();
  return page;
}
