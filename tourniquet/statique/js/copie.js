// Dernière lecture du serveur, gardée sur l'appareil pour ouvrir le site sans attendre et le consulter hors connexion.
// Elle s'efface à la déconnexion et ne se rend qu'au compte à qui elle appartient.
export const CLE = 'copie';
const FORMAT = 2; // à augmenter si la forme des données change : une copie d'un autre format est ignorée

/** À qui est la copie, même écrite par une autre version du site. Rien s'il n'y en a pas. */
export function proprietaire() {
  try {
    return JSON.parse(localStorage.getItem(CLE))?.etat?.compte?.email ?? null;
  } catch {
    return null;
  }
}

/** `email` : compte attendu ; sans lui, la copie dit elle-même à qui elle est. */
export function lireCopie(email) {
  try {
    const c = JSON.parse(localStorage.getItem(CLE));
    const sien = c?.etat?.compte?.email;
    return c?.format === FORMAT && sien && sien === (email ?? sien) ? c : null;
  } catch {
    return null;
  }
}

export function garderCopie(etat, donnees) {
  if (!donnees || !etat?.compte) return;
  try {
    localStorage.setItem(CLE, JSON.stringify({ format: FORMAT, le: Date.now(), etat, donnees }));
  } catch {
    effacerCopie(); // stockage plein ou refusé : mieux vaut aucune copie qu'une vieille
  }
}

export function effacerCopie() {
  try { localStorage.removeItem(CLE); } catch { /* stockage refusé : rien n'a été gardé */ }
}
