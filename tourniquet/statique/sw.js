// Garde les fichiers du site sur l'appareil : il s'ouvre tout de suite, même sans connexion. Le serveur ajoute devant
// VERSION et FICHIERS. Une page est toujours servie par une seule version ; les données ne passent jamais par ici.
const NOM = `site-${VERSION}`;

addEventListener('install', e => e.waitUntil(
  caches.open(NOM).then(c => c.addAll(FICHIERS.map(f => new Request(f, { cache: 'reload' }))))));

addEventListener('activate', e => e.waitUntil(
  caches.keys().then(noms => Promise.all(noms.filter(n => n.startsWith('site-') && n !== NOM).map(n => caches.delete(n))))));

addEventListener('message', e => { if (e.data === 'prendre') skipWaiting(); });

addEventListener('fetch', e => {
  const { pathname, origin } = new URL(e.request.url);
  if (e.request.method !== 'GET' || origin !== location.origin || !FICHIERS.includes(pathname)) return;
  e.respondWith(caches.open(NOM).then(c => c.match(pathname, { ignoreVary: true })).then(r => r ?? fetch(e.request)));
});
