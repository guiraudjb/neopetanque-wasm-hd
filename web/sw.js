/*
 * Neo Pétanque HD — Service Worker PWA (installable + jeu hors ligne)
 * Compatible GitHub Pages (chemins 100 % relatifs) et localhost.
 */
'use strict';

const SHELL_CACHE  = 'neopetanque-shell-v55';
const ASSETS_CACHE = 'neopetanque-assets-v50';

const SHELL_FILES = [
  './',
  './index.html',
  './style.css?v=55',
  './app.js?v=55',
  './online.js?v=55',
  './pwa.js?v=55',
  './manifest.json?v=55',
  './core/neopetanque.js?v=55',
  './core/neopetanque.wasm',
  './icons/icon-192.png',
  './icons/icon-512.png',
  './icons/apple-touch-icon.png',
  './icons/favicon-32.png',
  './assets/portraits/canon_0.webp',
  './assets/portraits/canon_1.webp',
  './assets/portraits/canon_2.webp',
  './assets/portraits/canon_3.webp',
  './assets/portraits/canon_4.webp',
  './assets/portraits/canon_5.webp',
  './assets/musiques.json',
  './assets/hd/manifest.json',
  './assets/wt/manifest.json',
  './assets/wt/stats.json',
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(SHELL_CACHE).then((cache) =>
      Promise.allSettled(SHELL_FILES.map((u) => cache.add(u)))
    ).then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  const keep = new Set([SHELL_CACHE, ASSETS_CACHE]);
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => !keep.has(k)).map((k) => caches.delete(k)))
    ).then(() => self.clients.claim())
  );
});

self.addEventListener('message', (event) => {
  if (event.data && event.data.type === 'SKIP_WAITING') {
    self.skipWaiting();
  }
});

function isHeavyAsset(pathname) {
  return (
    pathname.includes('/assets/hd/atlas_') ||
    pathname.includes('/assets/hd-tv/atlas_') ||
    pathname.includes('/assets/sons/') ||
    pathname.includes('/assets/musiques_yue2/') ||
    pathname.includes('/assets/wt/decors/') ||
    pathname.includes('/assets/wt/abords/') ||
    pathname.includes('/assets/wt/persos/') ||
    pathname.includes('/assets/wt/fanny/') ||
    (pathname.includes('/assets/wt/ambiance/') && pathname.endsWith('.webp')) ||
    pathname.includes('/assets/wt/quiz/') ||
    pathname.includes('/assets/wt/hymnes/') ||
    pathname.includes('/assets/wt/musiques/') ||
    pathname.includes('/icons/')
  );
}

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;

  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  if (url.protocol !== 'http:' && url.protocol !== 'https:') return;

  // Assets médias volumineux : Cache-First (chargement instantané + hors ligne)
  if (isHeavyAsset(url.pathname)) {
    event.respondWith(
      caches.open(ASSETS_CACHE).then(async (cache) => {
        const hit = await cache.match(req, { ignoreSearch: false });
        if (hit) return hit;
        // Planches de gestes et atlas remplacés au fil de l'eau : une autre version en cache ne sert que hors ligne
        const evolutif = url.pathname.includes('/assets/wt/persos/') || url.pathname.includes('/assets/wt/fanny/gestes/') ||
          url.pathname.includes('/assets/wt/fanny/bustes/') ||
          url.pathname.includes('/atlas_');
        const ancien = await cache.match(req, { ignoreSearch: true });
        if (ancien && !evolutif) return ancien;
        try {
          const resp = await fetch(req);
          if (!resp.ok && ancien) return ancien;
          if (resp && resp.ok && resp.status === 200) {
            if (ancien) await cache.delete(req, { ignoreSearch: true });
            cache.put(req, resp.clone()).catch(() => {});
          }
          return resp;
        } catch (err) {
          if (ancien) return ancien;
          throw err;
        }
      })
    );
    return;
  }

  // App Shell (HTML, JS, CSS, WASM, manifestes JSON) : Network-First avec repli hors ligne
  event.respondWith(
    caches.open(SHELL_CACHE).then(async (cache) => {
      try {
        const resp = await fetch(req);
        if (resp && resp.ok && resp.status === 200) {
          cache.put(req, resp.clone()).catch(() => {});
        }
        return resp;
      } catch {
        const cached = await cache.match(req) || await cache.match(req, { ignoreSearch: true });
        if (cached) return cached;
        if (req.mode === 'navigate') {
          const fallback = await cache.match('./index.html') || await cache.match('./');
          if (fallback) return fallback;
        }
        return new Response('Hors ligne', { status: 503, statusText: 'Offline' });
      }
    })
  );
});
