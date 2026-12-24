// Fichiers du site gardés sur l'appareil. Une nouvelle version se prépare à l'écart, puis prend la place de l'ancienne
// à l'ouverture suivante, ou quand la page passe en arrière-plan.
export async function suivreVersions(libre) {
  if (!('serviceWorker' in navigator)) return; // absent hors HTTPS
  const sw = navigator.serviceWorker;
  let demandee = false;
  sw.addEventListener('controllerchange', () => { if (demandee) location.reload(); });
  let suivi;
  try {
    suivi = await sw.register('/sw.js', { updateViaCache: 'none' });
  } catch {
    return;
  }
  const prendre = () => {
    if (!suivi.waiting || !sw.controller) return;
    demandee = true;
    suivi.waiting.postMessage('prendre');
  };
  prendre();
  document.addEventListener('visibilitychange', async () => {
    if (document.hidden) { if (await libre()) prendre(); } else suivi.update().catch(() => {});
  });
}
