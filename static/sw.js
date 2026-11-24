const CACHE_NAME = 'amar-erp-v2';
self.addEventListener('install', (e) => { self.skipWaiting(); });
self.addEventListener('fetch', (e) => {});const CACHE_NAME = 'amar-erp-v2';
const URLS_TO_CACHE = [
  '/login',
  '/static/css/style.css',
  '/manifest.json'
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then(cache => cache.addAll(URLS_TO_CACHE)).catch(() => {})
  );
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then(keys => Promise.all(
      keys.filter(k => k !== CACHE_NAME).map(k => caches.delete(k))
    ))
  );
  self.clients.claim();
});

// Network-first strategy (data fresh rahe, offline pe cache se serve)
self.addEventListener('fetch', (event) => {
  if (event.request.method !== 'GET') return;
  const url = new URL(event.request.url);
  if (url.origin !== location.origin) return;

  event.respondWith(
    fetch(event.request)
      .then(resp => {
        // Static assets ko cache karo
        if (event.request.url.includes('/static/')) {
          const respClone = resp.clone();
          caches.open(CACHE_NAME).then(c => c.put(event.request, respClone)).catch(()=>{});
        }
        return resp;
      })
      .catch(() => caches.match(event.request))
  );
});
