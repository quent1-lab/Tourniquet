// Dernière lecture du serveur, gardée sur l'appareil pour ouvrir le site sans attendre et le consulter hors connexion.
// Elle s'efface à la déconnexion.
const CLE = 'copie';
const FORMAT = 2; // à augmenter si la forme des données change : une copie d'un autre format est ignorée

export function lireCopie() {
  try {
    const c = JSON.parse(localStorage.getItem(CLE));
    return c?.format === FORMAT ? c : null;
  } catch {
    return null;
  }
}

export function garderCopie(etat, donnees) {
  if (!donnees) return;
  try {
    localStorage.setItem(CLE, JSON.stringify({ format: FORMAT, le: Date.now(), etat, donnees }));
  } catch {
    effacerCopie(); // stockage plein ou refusé : mieux vaut aucune copie qu'une vieille
  }
}

export function effacerCopie() {
  try { localStorage.removeItem(CLE); } catch { /* stockage refusé : rien n'a été gardé */ }
}
