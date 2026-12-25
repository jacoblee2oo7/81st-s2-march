self.addEventListener("install", () => { self.skipWaiting(); });
self.addEventListener("activate", (event) => {
  event.waitUntil((async () => {
    try { await self.registration.unregister(); } catch (_) {}
    const clients = await self.clients.matchAll({ type: "window" });
    for (const c of clients) { if (c.navigate) { try { await c.navigate("../"); } catch (_) {} } }
  })());
});
