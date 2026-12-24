export class ErreurApi extends Error {
  constructor(code, message) { super(message); this.code = code; }
}

let deconnecte = () => {};
/** Appelé quand la session a expiré en cours d'usage. */
export const quandDeconnecte = f => { deconnecte = f; };

let reseau = () => {};
/** Appelé à chaque échange : vrai si le serveur a répondu. */
export const quandReseau = f => { reseau = f; };

const PANNE = [502, 503, 504]; // le site redémarre derrière son proxy

async function appeler(methode, chemin, corps) {
  let reponse;
  try {
    reponse = await fetch(`/api/v1${chemin}`, {
      method: methode,
      headers: corps ? { 'Content-Type': 'application/json' } : {},
      body: corps && JSON.stringify(corps),
      keepalive: methode !== 'GET' && JSON.stringify(corps ?? '').length < 50_000, // part même si la page se ferme
    });
  } catch { /* sans réponse, voir juste après */ }
  const joint = Boolean(reponse) && !PANNE.includes(reponse.status);
  reseau(joint);
  if (!joint) throw new ErreurApi('reseau', 'Le serveur ne répond pas. Vérifie ta connexion.');
  if (reponse.status === 204) return null;
  const donnees = await reponse.json().catch(() => ({}));
  if (reponse.ok) return donnees;
  const erreur = new ErreurApi(donnees.code ?? 'erreur', donnees.message ?? 'Une erreur est survenue.');
  if (reponse.status === 401 && chemin !== '/connexion') deconnecte();
  throw erreur;
}

export const lire = chemin => appeler('GET', chemin);
export const envoyer = (chemin, corps = {}) => appeler('POST', chemin, corps);
export const remplacer = (chemin, corps) => appeler('PUT', chemin, corps);
export const supprimer = chemin => appeler('DELETE', chemin);
