// Build 21 Expo Router SPA migration — evict stale Dec 25 cache & unregister legacy SW
self.addEventListener("install", () => { self.skipWaiting(); });
self.addEventListener("activate", (event) => {
  event.waitUntil((async () => {
    try {
      const keys = await caches.keys();
      await Promise.all(keys.map((k) => caches.delete(k)));
    } catch (_) {}
    try {
      await self.registration.unregister();
    } catch (_) {}
    const clients = await self.clients.matchAll({ type: "window" });
    for (const c of clients) {
      if (c.navigate) {
        try { await c.navigate(c.url); } catch (_) {}
      }
    }
  })());
});
