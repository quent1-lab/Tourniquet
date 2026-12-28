// Valider une étape depuis une liste : l'écran suit, la barre permet d'annuler et de dire sa maîtrise.
import { evaluer, retirer, valider } from '../actions.js';
import { avancement, etapeDe, fois, prevus, R, tours } from '../suivi.js';
import { barre } from './barre.js';
import { balayer } from './item.js';

/** `apres(tourAvant)` accorde la page, `annule()` la prépare à un retour en arrière.
    Rend, si un tour de l'item vient d'être bouclé, `{ boucle }` : le module l'est-il aussi ? */
export function validerEtape(i, etape, { ligne, apres, annule = () => {} }) {
  if (fois(i, etape) >= prevus(etape)) return null;
  const m = i.module;
  const tourModule = avancement(m).tour;
  const avant = tours(i);
  valider(i, etape);
  navigator.vibrate?.(8);
  apres(tourModule);
  const annuler = () => { retirer(i, etape); annule(); apres(); };
  const nom = `${i.sdd ? 'SDD' : 'Item'} ${i.numero ?? i.libelle}`;
  if (tours(i) === avant) {
    barre(`${nom} : ${etapeDe(etape).nom}, tour ${fois(i, etape)}`, annuler);
    return null;
  }
  const boucle = avancement(m).fini || avancement(m).tour > tourModule;
  if (ligne) balayer(ligne, tours(i));
  barre(boucle ? `Tour ${tourModule} bouclé sur tout le ${m.nom.toLowerCase()} ! ${nom}, tu le sens comment ?`
    : `${nom}, tour ${tours(i)} bouclé. Tu le sens comment ?`, annuler,
  R.niveaux.map(n => ({ ...n, choisir() { evaluer(i, n.cle); apres(); } })));
  return { boucle };
}
