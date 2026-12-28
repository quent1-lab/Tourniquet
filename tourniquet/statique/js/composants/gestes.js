// Valider une étape depuis une liste : l'écran suit, la barre permet d'annuler et de dire sa maîtrise.
import { evaluer, noter, retirer, valider } from '../actions.js';
import { avancement, etapeDe, fait, fois, nombre, prevus, R, termine, tours } from '../suivi.js';
import { barre } from './barre.js';
import { balayer } from './item.js';
import { saisirNote } from './note.js';

/** `apres(tourAvant)` accorde la page, `annule()` la prépare à un retour en arrière.
    Rend, si un tour de l'item vient d'être bouclé, `{ boucle }` : le module l'est-il aussi ? */
export function validerEtape(i, etape, { ligne, apres, annule = () => {} }) {
  if (fois(i, etape) >= prevus(etape)) return null;
  const m = i.module;
  const tourModule = avancement(m).tour;
  const avant = tours(i);
  const complet = termine(i);
  valider(i, etape);
  navigator.vibrate?.(8);
  apres(tourModule);
  const annuler = () => { retirer(i, etape); annule(); apres(); };
  const nom = `${i.sdd ? 'SDD' : 'Item'} ${i.numero ?? i.libelle}`;
  const e = etapeDe(etape);
  const tour = fois(i, etape);
  const niveaux = R.niveaux.map(n => ({ ...n, choisir() { evaluer(i, n.cle); apres(); demander(null); } }));
  let aNoter = e.notee;
  /** Le niveau et la note se demandent ensemble ; répondre à l'un laisse l'autre. */
  function demander(texte, choix = []) {
    if (!texte && !aNoter) return;
    barre(texte ?? `${nom}, ${e.nom.toLowerCase()} : ta note ?`, annuler, choix, aNoter && saisirNote(`${nom}, ${fait(e, tour)}`, note => {
      aNoter = false;
      noter(i, etape, tour, note);
      apres();
      const dit = `${nom} : ${nombre(note)} sur ${R.bareme}`;
      if (choix.length) demander(`${dit}. Tu le sens comment ?`, choix);
      else barre(dit, () => { noter(i, etape, tour, null); apres(); });
    }));
  }
  const fini = termine(i) && !complet;
  if (tours(i) === avant && !fini) {
    demander(`${nom} : ${fait(e, tour)}`);
    return null;
  }
  const boucle = avancement(m).fini || avancement(m).tour > tourModule;
  const bilan = avancement(m).fini ? `${m.nom} terminé !` : `Tour ${tourModule} bouclé sur tout le ${m.nom.toLowerCase()} !`;
  if (ligne) balayer(ligne, tours(i));
  demander(boucle ? `${bilan} ${nom}, tu le sens comment ?`
    : `${nom}${fini ? ` terminé${i.sdd ? 'e' : ''}` : `, tour ${tours(i)} bouclé`}. Tu le sens comment ?`, niveaux);
  return { boucle };
}
