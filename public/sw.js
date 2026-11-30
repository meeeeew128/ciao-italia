const cacheName = 'ciao-italia-v2';
const scope = self.registration.scope;
const shell = ['./', './index.html', './app.js', './style.css', './manifest.webmanifest',
  './icon.svg', './icon-192.png', './icon-512.png', './art.jpg', './design.jpg', './style.jpg', './life.jpg', './travel.jpg', './cinema.jpg',
  './tech.jpg', './news.jpg', './articles.json'];
self.addEventListener('install', event => {
  event.waitUntil(caches.open(cacheName).then(cache => cache.addAll(shell)).then(() => self.skipWaiting()));
});
self.addEventListener('activate', event => {
  event.waitUntil(caches.keys().then(keys => Promise.all(keys
    .filter(key => key.startsWith('ciao-italia-') && key !== cacheName).map(key => caches.delete(key))))
    .then(() => self.clients.claim()));
});
self.addEventListener('fetch', event => {
  const request = event.request;
  if (request.method !== 'GET' || !request.url.startsWith(scope)) return;
  const isPage = request.mode === 'navigate';
  if (!isPage && !shell.includes('./' + request.url.slice(scope.length))) return;
  event.respondWith((async () => {
    const cache = await caches.open(cacheName);
    try {
      const response = await fetch(request);
      if (response.ok) await cache.put(request, response.clone());
      return response;
    } catch {
      return (await cache.match(request)) || (isPage && await cache.match('./index.html')) || Response.error();
    }
  })());
});
