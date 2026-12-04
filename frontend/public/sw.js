// AgriSense service worker: the app opens offline; API calls always go to the network.
// Pages: network first (a new version shows at once), cached copy when offline.
// /assets/*: file names carry a content hash, so a cached copy is always correct (cache first).
const CACHE = 'agrisense-shell-v3'
self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(['/', '/manifest.webmanifest', '/icon.svg'])))
  self.skipWaiting()
})
self.addEventListener('activate', (e) => {
  e.waitUntil(caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k)))))
  self.clients.claim()
})
const put = (req, res) => { if (res.ok) { const copy = res.clone(); caches.open(CACHE).then((c) => c.put(req, copy)) } return res }
self.addEventListener('fetch', (e) => {
  const url = new URL(e.request.url)
  if (e.request.method !== 'GET' || url.pathname.startsWith('/api') || url.origin !== location.origin) return
  if (url.pathname.startsWith('/assets/')) {
    e.respondWith(caches.match(e.request).then((hit) => hit || fetch(e.request).then((res) => put(e.request, res))))
    return
  }
  if (e.request.mode === 'navigate') {
    e.respondWith(fetch(e.request).then((res) => put('/', res)).catch(() => caches.match('/')))
    return
  }
  e.respondWith(fetch(e.request).then((res) => put(e.request, res)).catch(() => caches.match(e.request)))
})
