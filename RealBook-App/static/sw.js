/* RealBook Navigator - the installed shell, and nothing else.
 *
 * The version below is stamped by the server from APP_VERSION, so every
 * release gets a fresh cache name and `activate` deletes the cache it replaced.
 * A player should never have to understand why the app looks old.
 *
 * /api is deliberately absent from every branch here. Everything the app
 * knows about the player lives there - the learner, the takes, the chart
 * images, the realtime secret - and a stale answer is worse than a slow one.
 * A cached secret would be a leak.
 */
const V = '__V__';
const CACHE = 'rb-shell-' + V;

const SHELL = [
  '/',
  '/static/index.html',
  '/manifest.webmanifest',
  '/static/branding/icon-192.png',
  '/static/branding/icon-512.png',
  '/static/branding/favicon.svg'
];

self.addEventListener('install', (event) => {
  event.waitUntil((async () => {
    const cache = await caches.open(CACHE);
    await Promise.all(SHELL.map((url) =>
      cache.add(new Request(url, { cache: 'reload' })).catch(() => {})));
    await self.skipWaiting();
  })());
});

self.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    const names = await caches.keys();
    await Promise.all(names.filter((n) => n !== CACHE).map((n) => caches.delete(n)));
    await self.clients.claim();
  })());
});

const isApi = (url) => url.pathname.startsWith('/api/');

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;   // never a third party
  if (isApi(url)) return;                            // the API is never cached

  // The shell: network first, cache only when the network is gone. A new
  // release is therefore live on the next load and the app still opens offline.
  if (req.mode === 'navigate') {
    event.respondWith((async () => {
      try {
        const fresh = await fetch(req);
        caches.open(CACHE).then((c) => c.put(req, fresh.clone())).catch(() => {});
        return fresh;
      } catch (err) {
        return (await caches.match(req)) || (await caches.match('/')) ||
               new Response('offline', { status: 503, headers: { 'Content-Type': 'text/plain' } });
      }
    })());
    return;
  }

  // Its own assets: cache first, refreshed quietly in the background.
  if (url.pathname.startsWith('/static/')) {
    event.respondWith((async () => {
      const hit = await caches.match(req);
      if (hit) {
        fetch(req).then((r) => {
          if (r && r.ok) caches.open(CACHE).then((c) => c.put(req, r.clone())).catch(() => {});
        }).catch(() => {});
        return hit;
      }
      const fresh = await fetch(req);
      if (fresh && fresh.ok) {
        caches.open(CACHE).then((c) => c.put(req, fresh.clone())).catch(() => {});
      }
      return fresh;
    })());
  }
});
