// Les situations de départ (SDD) des ECOS, par année. Une SDD présente dans deux modules n'a qu'un suivi.
import { entrainements } from '../composants/entrainements.js';
import { creerParcours } from '../composants/parcours.js';
import { el } from '../dom.js';
import { annees, avancement, memoire } from '../suivi.js';

export const titre = 'ECOS';
export const suivi = true;

function courant() {
  const remplis = annees.flatMap(a => a.modules).filter(m => m.items.length);
  return remplis.find(m => m.items.includes(memoire.derniereSdd)) ?? remplis.find(m => !avancement(m).fini) ?? remplis[0];
}
const parcours = creerParcours({ groupes: () => annees, courant, nomGroupe: 'Année', cherche: 'Numéro ou mot', classe: 'ecos', suite: entrainements });

export const dessiner = contexte => (annees.length ? parcours.dessiner(contexte)
  : el('div', { class: 'entree carte' }, el('h1', {}, 'Pas encore de SDD'),
    el('p', { class: 'doux' }, 'Les situations de départ s’ajoutent depuis le profil d’un compte d’administration.')));
