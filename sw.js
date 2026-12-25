// 81st MBCT S2 Tactical Workbench — Network-First + Instant Offline Cache Service Worker
const CACHE_NAME = "81mbct-s2-march-dc36d53342";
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
      Promise.all(PRECACHE_ASSETS.map((url) => fetch(url, { cache: "reload" }).then((r) => cache.put(url, r))))
    ).then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)));
    await self.clients.claim();
  })());
});

self.addEventListener("fetch", (event) => {
  if (event.request.method !== "GET") return;
  const reqPath = new URL(event.request.url).pathname;
  const swDir = new URL("./", self.registration.scope).pathname;
  const isNav = event.request.mode === "navigate" || event.request.destination === "document";
  if (
    reqPath.endsWith("/desktop.html") ||
    reqPath.endsWith("/simulator.html") ||
    reqPath.endsWith(".pdf") ||
    reqPath.endsWith(".zip") ||
    reqPath.endsWith(".mp4") ||
    (isNav && reqPath !== swDir && reqPath !== (swDir + "index.html"))
  ) return;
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
          if (resp && resp.status === 200) {
            const copy = resp.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put("./index.html", copy));
            if (!settled) {
              settled = true;
              resolve(resp);
            }
            return;
          }
          if (!settled) {
            caches.match("./index.html", { ignoreSearch: true }).then((c) => { settled = true; resolve(c || resp); });
          }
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
