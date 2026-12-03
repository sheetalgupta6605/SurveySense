/**
 * Smart Survey Service Worker
 * Strategy:
 *   - API calls (/api/*)   → Network-first with offline fallback
 *   - Everything else      → Network-first (never serve stale JS/CSS chunks)
 */

const CACHE_NAME = 'smart-survey-v3';

// ── Install: skip waiting so new SW activates immediately ──────────────────
self.addEventListener('install', () => {
  self.skipWaiting();
});

// ── Activate: clean ALL old caches ─────────────────────────────────────────
self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.map((k) => caches.delete(k)))
    )
  );
  self.clients.claim();
});

// ── Fetch: network-first for everything ────────────────────────────────────
self.addEventListener('fetch', (event) => {
  const { request } = event;
  const url = new URL(request.url);

  // Skip non-GET and chrome-extension requests
  if (request.method !== 'GET' || url.protocol === 'chrome-extension:') {
    return;
  }

  // Private API responses and uploads must never be cached or restored offline.
  if (url.pathname.startsWith('/api/') || url.pathname.startsWith('/uploads/') || request.headers.has('Authorization')) {
    event.respondWith(fetch(request).catch(() => new Response(
      JSON.stringify({ detail: 'You are offline.' }),
      { status: 503, headers: { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' } }
    )));
    return;
  }

  // Network-first for JS/CSS chunks (never cache these - they have hashed names)
  if (url.pathname.match(/\.(js|css|jsx|ts|tsx)(\?.*)?$/)) {
    event.respondWith(networkFirst(request, false));
    return;
  }

  // Network-first for everything else
  event.respondWith(networkFirst(request, true));
});

async function networkFirst(request, cacheOnSuccess) {
  try {
    const response = await fetch(request);
    if (cacheOnSuccess && response.ok) {
      const cache = await caches.open(CACHE_NAME);
      cache.put(request, response.clone());
    }
    return response;
  } catch {
    // Try cache as fallback
    const cached = await caches.match(request);
    if (cached) return cached;
    // SPA fallback
    if (request.destination === 'document') {
      const fallback = await caches.match('/index.html');
      if (fallback) return fallback;
    }
    // API offline message
    if (new URL(request.url).pathname.startsWith('/api/')) {
      return new Response(
        JSON.stringify({ detail: 'You are offline.' }),
        { status: 503, headers: { 'Content-Type': 'application/json' } }
      );
    }
    return new Response('Offline', { status: 503 });
  }
}
