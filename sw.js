// 오프라인 동작용 서비스 워커
// 전략: 캐시에서 즉시 보여주고(오프라인 OK), 인터넷이 되면 뒤에서 새 버전으로 갱신
const CACHE = 'kanji1026-v31';
const CORE = ['./', './index.html', './guide.html', './n4.html', './sjpt.html', './step.html', './manifest.webmanifest',
  './icons/icon-180.png', './icons/icon-192.png', './icons/icon-512.png'];
const DATA = ['./data/index.js', './data/gram.js', './data/vocab.js', './data/kana.js', './data/listen.js', './data/pos.js', './data/vocd.js', './data/parts.js', './data/bunpo.js', './data/dokkai.js', './data/n4drill.js', './data/clips.js', './data/kidx.js', './data/accent.js', ...[1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11].map(g => `./data/g${g}.js`)];  // 없는 파일은 건너뜀 · 11 = 상용 밖(단어장) 찾아보기

self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE).then(async c => {
    await c.addAll(CORE);
    await Promise.all(DATA.map(u => c.add(u).catch(() => {})));
  }).then(() => self.skipWaiting()));
});

self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});

// 인터넷 우선(최신 버전 즉시 반영) → 실패하면 저장본(오프라인)
self.addEventListener('fetch', e => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const host = new URL(req.url).hostname;
  // 일본어 글꼴(Google Fonts): 한 번 받으면 저장본 사용 → 오프라인에서도 같은 글꼴
  if (host === 'fonts.googleapis.com' || host === 'fonts.gstatic.com') {
    e.respondWith(caches.open(CACHE).then(async c => {
      const hit = await c.match(req);
      if (hit) return hit;
      try { const res = await fetch(req); if (res.ok || res.type === 'opaque') c.put(req, res.clone()); return res; }
      catch (err) { return new Response('', { status: 503 }); }
    }));
    return;
  }
  if (new URL(req.url).origin !== location.origin) return;
  // 음성(mp3)은 서비스 워커를 거치지 않음 — 아이폰 Safari는 음성을 조각(Range)으로만 받는데, 서비스 워커가 통째로 돌려주면 재생에 실패함.
  // 음성 버튼용 낱개 음성(data/audio/c/)은 수 KB라 브라우저 자체 저장(HTTP 캐시)으로 두 번째부터 즉시 재생
  if (req.headers.has('range') || new URL(req.url).pathname.includes('/data/audio/')) return;
  e.respondWith(caches.open(CACHE).then(async c => {
    try {
      const res = await fetch(req, { cache: 'no-cache' });
      if (res.ok) c.put(req, res.clone());
      return res;
    } catch (err) {
      const hit = await c.match(req, { ignoreSearch: true });
      return hit || new Response('오프라인 상태예요', { status: 503, headers: { 'Content-Type': 'text/plain; charset=utf-8' } });
    }
  }));
});
