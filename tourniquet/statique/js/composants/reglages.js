// Cartes de réglages de la page Profil. Chaque geste s'enregistre aussitôt ; un refus du serveur redessine la page.
import { choisirStyle, defaire, regler } from '../actions.js';
import { el, icone, remplir } from '../dom.js';
import { preparer } from '../pages/depart.js';
import { appliquerStyle, styleCourant } from '../styles.js';
import { compterEtape, pluriel, quand } from '../suivi.js';
import { barre } from './barre.js';

const MODULES_APERCU = [300, 149, 205]; // teintes montrées dans l'aperçu d'un style
const revenir = () => {}; // la page redessinée relit le serveur

const carte = (titre, aide, ...contenu) =>
  el('section', { class: 'carte' }, el('h2', {}, titre), el('p', { class: 'aide' }, aide), contenu);
const rangee = (nom, commande) => el('div', { class: 'reg' }, nom && el('span', {}, nom), commande);

/** Repliée : on choisit son style une fois. Le nom du style en cours reste lisible sans l'ouvrir. */
export function carteStyle(profil) {
  const courant = el('span');
  const nommer = () => { courant.textContent = profil.styles.find(({ cle }) => cle === styleCourant())?.nom ?? ''; };
  nommer();
  return el('details', { class: 'carte pliable' }, el('summary', {}, el('h2', {}, 'Style'), courant, icone('apres')),
    el('p', { class: 'aide' }, 'Change le fond, les modules et le bloc-notes, sur tous tes appareils.'),
    el('div', { class: 'styles', role: 'radiogroup', 'aria-label': 'Style' }, profil.styles.map(({ cle, nom }) =>
      el('label', { class: 'apercu', 'data-style': cle },
        el('input', { type: 'radio', name: 'style', value: cle, checked: styleCourant() === cle, onchange() {
          const avant = styleCourant();
          appliquerStyle(cle);
          nommer();
          choisirStyle(cle, () => { appliquerStyle(avant); nommer(); });
        } }),
        el('span', { class: 'teintes', 'aria-hidden': 'true' },
          MODULES_APERCU.map(t => el('i', { class: 'pm', variables: { '--mh': t } })), el('i', { class: 'mes' }), el('i', { class: 'bla' })),
        el('b', {}, nom, icone('coche'))))));
}

/** `x[cle]` va de 1 à `maximum` ; `envoi()` : ce qui part au serveur après un changement. */
function compteur(x, cle, maximum, nom, envoi) {
  const valeur = el('b', { 'aria-live': 'polite' });
  const bouton = (pas, signe, mot) => el('button', { type: 'button', 'aria-label': `${mot}, ${nom}`, onclick() {
    x[cle] += pas;
    dessiner();
    regler(envoi(), revenir);
  } }, signe);
  const moins = bouton(-1, '−', 'Moins');
  const plus = bouton(1, '+', 'Plus');
  function dessiner() {
    valeur.textContent = x[cle];
    moins.disabled = x[cle] <= 1;
    plus.disabled = x[cle] >= maximum;
  }
  dessiner();
  return el('span', { class: 'compteur' }, moins, valeur, plus);
}

const de = nom => (/^[aeiouyéèê]/i.test(nom) ? `d’${nom}` : `de ${nom}`);

/** Un nombre par étape suivie ; pour ce qui se compte à part, aussi le tour après lequel le proposer. */
const nombres = (profil, etapes = profil.etapes.filter(e => e.suivie), par = 'item') => etapes.flatMap(e => {
  const nom = e.a_part ? `${compterEtape(2, e).slice(2)} par ${par}` : `Tours ${de(e.nom)}`;
  return [
    rangee(nom.replace(/^./, x => x.toUpperCase()), compteur(e, 'passages', profil.passages_max, nom, () => ({ tours: { [e.cle]: e.passages } }))),
    e.a_part && e.apres && rangee(`${e.nom} proposé après le tour`,
      compteur(e, 'apres', profil.passages_max, `tour après lequel proposer le ${e.nom}`, () => ({ apres: { [e.cle]: e.apres } }))),
  ].filter(Boolean);
});

/** Choix multiple dont au moins un reste retenu. */
function choix(profil, cle, identifiant, apres = () => {}) {
  const boutons = profil[cle].map(x => el('button', { type: 'button', onclick() {
    x.suivie = !x.suivie;
    dessiner();
    apres();
    regler({ [cle]: profil[cle].filter(y => y.suivie).map(y => y[identifiant]) }, revenir);
  } }, x.nom));
  function dessiner() {
    const seul = profil[cle].filter(x => x.suivie).length === 1;
    profil[cle].forEach((x, i) => {
      boutons[i].setAttribute('aria-pressed', String(x.suivie));
      boutons[i].disabled = seul && x.suivie;
    });
  }
  dessiner();
  return el('span', { class: 'choix-multiple' }, boutons);
}

function ajoutGroupe({ id, items, sdd, modules, cree_le: instant }) {
  return el('div', { class: 'reg' },
    el('span', {}, 'Dernier ajout groupé',
      el('small', {}, `${items ? `${pluriel(modules, 'module')}, ${pluriel(items, 'item')}` : `${sdd} SDD`}, ${quand(instant).toLowerCase()}`)),
    el('button', { type: 'button', class: 'second', async onclick(e) {
      e.target.disabled = true;
      let texte = 'Ajout groupé annulé';
      try {
        await defaire(id);
      } catch (erreur) {
        texte = `Pas annulé. ${erreur.message}`;
      }
      dispatchEvent(new Event('redessiner'));
      barre(texte);
    } }, 'Annuler cet ajout'));
}

export function carteRevisions(profil) {
  const tours = el('div', { class: 'regs' }, nombres(profil));
  return carte('Révisions', 'Ne change que ton affichage. Rien n’est effacé : ce que tu masques revient si tu changes d’avis.',
    rangee('Étapes suivies', choix(profil, 'etapes', 'cle', () => remplir(tours, ...nombres(profil)))),
    tours,
    rangee('À l’ouverture', el('select', { 'aria-label': 'Module montré à l’ouverture',
      onchange: e => regler({ semestre: e.target.value || null }, revenir) },
    el('option', { value: '' }, 'Dernier module travaillé'),
    profil.semestres.map(s => el('option', { value: s.id, selected: s.id === profil.semestre }, s.nom)))),
    rangee('Tours déjà faits avant le site', el('button', { type: 'button', class: 'second', onclick() {
      preparer();
      location.hash = 'depart';
    } }, 'Indiquer')),
    profil.lot && ajoutGroupe(profil.lot));
}

export const carteEcos = profil => carte('ECOS', 'Le nombre de tours de chaque étape, pour les SDD.', ...nombres(profil, profil.etapes_ecos, 'SDD'));

export const carteAnnales = profil => carte('Annales', 'Les années à travailler, pour toi.',
  rangee('', choix(profil, 'annees', 'nom')), rangee('Sessions par année',
    compteur(profil, 'sessions', profil.sessions_max, 'sessions par année', () => ({ sessions: profil.sessions }))));
