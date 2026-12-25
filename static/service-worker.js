const CACHE_NAME = 'fvc-shell-v16';
const SHELL_ASSETS = [
  '/login',
  '/app',
  '/inscribirme',
  '/static/manifest.webmanifest',
  '/static/icons/fvc.svg',
  '/static/logo.png',
  '/static/css/public.css',
  '/static/css/app.css?v=20261222-6',
  '/static/js/pwa.js',
  '/static/js/core.js?v=20261222-6',
  '/static/js/app.js?v=20261222-13',
];
const CACHEABLE_PATHS = new Set(SHELL_ASSETS.map(asset => new URL(asset, self.location.origin).pathname));

self.addEventListener('install', event => {
  event.waitUntil(
    caches.open(CACHE_NAME)
      .then(cache => cache.addAll(SHELL_ASSETS))
      .then(() => self.skipWaiting()),
  );
});

self.addEventListener('activate', event => {
  event.waitUntil(
    caches.keys()
      .then(keys => Promise.all(
        keys.filter(key => key.startsWith('fvc-shell-') && key !== CACHE_NAME)
          .map(key => caches.delete(key)),
      ))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener('fetch', event => {
  const request = event.request;
  const url = new URL(request.url);
  if (
    request.method !== 'GET'
    || url.origin !== self.location.origin
    || !CACHEABLE_PATHS.has(url.pathname)
  ) {
    return;
  }

  event.respondWith((async () => {
    const cache = await caches.open(CACHE_NAME);
    try {
      const response = await fetch(request, { cache: 'no-cache' });
      if (response.ok) await cache.put(request, response.clone());
      return response;
    } catch (error) {
      const cached = await cache.match(request) || await cache.match(url.pathname);
      if (cached) return cached;
      console.warn('No hay una copia local disponible para esta pantalla.', error);
      return new Response('Esta pantalla no está disponible sin conexión.', {
        status: 503,
        headers: { 'Content-Type': 'text/plain; charset=utf-8' },
      });
    }
  })());
});
