// OPIC 도움이 — 화면은 인터넷 없이도 열리게 저장. 소리(mp3)는 아이폰이 조각으로 받아야 하므로 관여하지 않는다.
const CACHE = 'opichelper-v5', CORE = ['./', './index.html', './data.js?v=4', './manifest.webmanifest', './icons/icon-180.png', './icons/icon-512.png'];
self.addEventListener('install', e => e.waitUntil(caches.open(CACHE).then(c => Promise.all(CORE.map(u => c.add(u).catch(() => {})))).then(() => self.skipWaiting())));
self.addEventListener('activate', e => e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k.startsWith('opichelper-') && k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim())));
self.addEventListener('fetch', e => {
  const r = e.request, u = new URL(r.url);
  if (r.method !== 'GET' || u.origin !== location.origin || u.pathname.includes('/audio/') || r.headers.has('range')) return;
  e.respondWith(caches.open(CACHE).then(async c => {
    try { const res = await fetch(r, { cache: 'no-cache' }); if (res.ok) c.put(r, res.clone()); return res; }
    catch (err) { return (await c.match(r, { ignoreSearch: true })) || new Response('오프라인 상태입니다.', { status: 503, headers: { 'Content-Type': 'text/plain; charset=utf-8' } }); }
  }));
});
