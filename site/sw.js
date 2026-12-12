// Müşteri Avı service worker.
// Sayfa ve veri: önce ağ (her zaman güncel), ağ yoksa son kayıtlı kopya.
// Simge, manifest ve yazı tipleri: önbellekten, arkada yenilenir.
// Kullanıcı tercihleri burada değil, localStorage'da durur; bu dosya onlara dokunmaz.
const CACHE = 'musteri-avi-v2';
const SHELL = ['./', './index.html', './manifest.webmanifest', './icon-192.png', './icon-512.png', './icon-maskable-512.png', './apple-touch-icon.png'];

self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', e => {
  e.waitUntil(
    caches.keys()
      .then(keys => Promise.all(keys.filter(k => k.startsWith('musteri-avi-') && k !== CACHE).map(k => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

async function networkFirst(req) {
  const cache = await caches.open(CACHE);
  const key = new URL(req.url); key.search = '';            // ?v=... önbellek anahtarına girmesin
  try {
    const res = await fetch(req);
    if (res.ok) cache.put(key.href, res.clone());
    return res;
  } catch (err) {
    const hit = (await cache.match(key.href)) || (req.mode === 'navigate' ? await cache.match('./index.html') : undefined);
    if (hit) return hit;
    throw err;
  }
}

async function staleWhileRevalidate(req) {
  const cache = await caches.open(CACHE);
  const hit = await cache.match(req);
  const fresh = fetch(req).then(res => { if (res.ok || res.type === 'opaque') cache.put(req, res.clone()); return res; }).catch(() => hit);
  return hit || fresh;
}

self.addEventListener('fetch', e => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  const sameOrigin = url.origin === self.location.origin;
  if (req.mode === 'navigate' || (sameOrigin && url.pathname.includes('/data/'))) {
    e.respondWith(networkFirst(req));
  } else if (sameOrigin || url.hostname.endsWith('fonts.googleapis.com') || url.hostname.endsWith('fonts.gstatic.com')) {
    e.respondWith(staleWhileRevalidate(req));
  }
});
