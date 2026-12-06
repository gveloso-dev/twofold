/* Twofold service worker: keeps the app shell for fast, installable loads. Money data (/api) is never cached. */
const CACHE = 'twofold-v6';
const SHELL = ['/', '/static/app.css', '/static/app.js', '/static/charts.js', '/static/home.js', '/static/plan.js', '/static/activity.js', '/static/savings.js', '/static/onboard.js', '/static/logo.svg', '/manifest.webmanifest', '/static/icon-192.png'];
self.addEventListener('install', (e) => { e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting())); });
self.addEventListener('activate', (e) => { e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== CACHE).map((k) => caches.delete(k)))).then(() => self.clients.claim())); });
self.addEventListener('fetch', (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== 'GET' || url.origin !== location.origin || url.pathname.startsWith('/api/')) return;
  // Network first so updates show right away; the cached shell is the fallback when the Mac can't be reached
  e.respondWith(fetch(e.request).then((r) => { if (r.ok) { const copy = r.clone(); caches.open(CACHE).then((c) => c.put(e.request, copy)); } return r; })
    .catch(() => caches.match(e.request).then((r) => r || caches.match('/'))));
});
