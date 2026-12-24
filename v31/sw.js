// 81st MBCT S2 Tactical Workbench — Network-First + Instant Offline Cache Service Worker
const CACHE_NAME = "81mbct-s2-march-f59ed311be";
const PRECACHE_ASSETS = [
  "./",
  "./index.html",
  "./manifest.webmanifest",
  "./apple-touch-icon.png",
  "./icon-192.png",
  "./icon-512.png",
  "./icon-maskable-512.png",
  "./favicon-32.png"
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) =>
      Promise.all(PRECACHE_ASSETS.map((url) => fetch(url, { cache: "no-cache" }).then((r) => cache.put(url, r))))
    ).then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)));
    await self.clients.claim();
    const winClients = await self.clients.matchAll({ type: "window" });
    for (const c of winClients) {
      try { await c.navigate(c.url); } catch (_) {}
    }
  })());
});

self.addEventListener("fetch", (event) => {
  if (event.request.method !== "GET") return;
  const isNav = event.request.mode === "navigate" || event.request.destination === "document";
  if (isNav) {
    event.respondWith(
      new Promise((resolve) => {
        let settled = false;
        const timer = setTimeout(() => {
          if (settled) return;
          caches.match("./index.html", { ignoreSearch: true }).then((cached) => {
            if (!settled && cached) { settled = true; resolve(cached); }
          });
        }, 3500);
        fetch(event.request, { cache: "no-cache" }).then((resp) => {
          clearTimeout(timer);
          if (settled) return;
          if (resp && resp.status === 200) {
            const copy = resp.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put("./index.html", copy));
            settled = true;
            resolve(resp);
            return;
          }
          caches.match("./index.html", { ignoreSearch: true }).then((c) => { settled = true; resolve(c || resp); });
        }).catch(() => {
          clearTimeout(timer);
          if (settled) return;
          caches.match("./index.html", { ignoreSearch: true }).then((c) => { settled = true; resolve(c); });
        });
      })
    );
    return;
  }
  event.respondWith(
    caches.match(event.request, { ignoreSearch: true }).then((cached) => {
      if (cached) return cached;
      return fetch(event.request).then((resp) => {
        if (resp && resp.status === 200 && resp.type === "basic") {
          const copy = resp.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(event.request, copy));
        }
        return resp;
      });
    })
  );
});
