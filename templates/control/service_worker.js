const PREFIX = "controlingresos-public-";
const CACHE = PREFIX + "v1-{{ version }}";
const OFFLINE = {{ offline|safe }};
const ASSETS = new Set({{ assets|safe }});

self.addEventListener("install", event => {
  event.waitUntil(caches.open(CACHE).then(cache => cache.addAll([OFFLINE, ...ASSETS])));
});

self.addEventListener("activate", event => {
  event.waitUntil(caches.keys().then(keys => Promise.all(
    keys.filter(key => key.startsWith(PREFIX) && key !== CACHE).map(key => caches.delete(key))
  )));
});

self.addEventListener("fetch", event => {
  const request = event.request;
  const url = new URL(request.url);
  // Las búsquedas, confirmaciones y anulaciones requieren la respuesta del servidor.
  if (request.method !== "GET" || url.origin !== self.location.origin) return;
  if (ASSETS.has(url.pathname) && !url.search) {
    event.respondWith(caches.open(CACHE).then(async cache => await cache.match(request) || fetch(request)));
  } else if (request.mode === "navigate") {
    // Nunca se almacenan páginas autenticadas, listados con RUT ni exportaciones.
    event.respondWith(fetch(request).catch(() => caches.open(CACHE).then(cache => cache.match(OFFLINE))));
  }
});
