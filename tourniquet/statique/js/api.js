export class ErreurApi extends Error {
  constructor(code, message) { super(message); this.code = code; }
}

let deconnecte = () => {};
/** Appelé quand la session a expiré en cours d'usage. */
export const quandDeconnecte = f => { deconnecte = f; };

async function appeler(methode, chemin, corps) {
  let reponse;
  try {
    reponse = await fetch(`/api/v1${chemin}`, {
      method: methode,
      headers: corps ? { 'Content-Type': 'application/json' } : {},
      body: corps && JSON.stringify(corps),
    });
  } catch {
    throw new ErreurApi('reseau', 'Le serveur ne répond pas. Vérifiez votre connexion.');
  }
  if (reponse.status === 204) return null;
  const donnees = await reponse.json().catch(() => ({}));
  if (reponse.ok) return donnees;
  const erreur = new ErreurApi(donnees.code ?? 'erreur', donnees.message ?? 'Une erreur est survenue.');
  if (reponse.status === 401 && chemin !== '/connexion') deconnecte();
  throw erreur;
}

export const lire = chemin => appeler('GET', chemin);
export const envoyer = (chemin, corps = {}) => appeler('POST', chemin, corps);
