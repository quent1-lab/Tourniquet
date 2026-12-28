import { annales } from '../composants/annales.js';
import { creerParcours } from '../composants/parcours.js';
import { moduleCourant } from '../objectifs.js';
import { semestres } from '../suivi.js';

export const titre = 'Semestre';
export const suivi = true;

export const { preparer, dessiner } = creerParcours({
  groupes: () => semestres.filter(s => s.modules.length), courant: moduleCourant,
  nomGroupe: titre, cherche: 'Numéro, mot, collège', suite: annales,
});
