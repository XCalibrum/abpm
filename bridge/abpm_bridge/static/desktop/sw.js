// Service worker of XBPM Desktop in the browser. Only the app shell is kept (files in /assets/ carry a hash in
// their names), never data: calls to /api and other origins go straight to the network.
const CACHE = "xbpm-desktop-shell-v1";
const BASE = new URL("./", self.location).pathname; // /desktop/
const OFFLINE = `<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>XBPM</title><style>body{font:16px system-ui,sans-serif;display:grid;place-items:center;min-height:90vh;margin:0;background:#06283d;color:#e8f4fb}div{max-width:26rem;text-align:center;padding:1rem;line-height:1.5}button{margin-top:1rem;font:inherit;padding:.6rem 1.2rem;border-radius:.6rem;border:0;background:#36c5b8;color:#032a26}</style></head><body><div><h1>XBPM</h1><p>Brak połączenia z serwerem. Sprawdź sieć i spróbuj ponownie.</p><p>No connection to the server. Check your network and try again.</p><button onclick="location.reload()">Odśwież / Reload</button></div></body></html>`;

self.addEventListener("install", () => self.skipWaiting());

self.addEventListener("activate", (event) => {
  event.waitUntil(
    (async () => {
      // only our own old caches: the XBPM worker on the same origin keeps its "xbpm-shell-" one
      for (const key of await caches.keys()) if (key.startsWith("xbpm-desktop-shell-") && key !== CACHE) await caches.delete(key);
      await self.clients.claim();
    })(),
  );
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  event.waitUntil(
    (async () => {
      const all = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
      const open = all.find((c) => c.url.startsWith(self.location.origin + BASE));
      if (open) return open.focus();
      return self.clients.openWindow(BASE + (event.notification.data?.hash ? "#" + event.notification.data.hash : ""));
    })(),
  );
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin || !url.pathname.startsWith(BASE)) return;

  if (req.mode === "navigate") {
    event.respondWith(
      (async () => {
        try {
          const res = await fetch(req);
          if (res.ok && res.headers.get("content-type")?.includes("text/html")) {
            (await caches.open(CACHE)).put(BASE, res.clone());
          }
          return res;
        } catch {
          return (await caches.match(BASE)) ?? new Response(OFFLINE, { status: 503, headers: { "Content-Type": "text/html; charset=utf-8" } });
        }
      })(),
    );
    return;
  }

  if (url.pathname.startsWith(BASE + "assets/") || url.pathname.startsWith(BASE + "icons/")) {
    event.respondWith(
      (async () => {
        const cache = await caches.open(CACHE);
        const hit = await cache.match(req);
        if (hit) return hit;
        const res = await fetch(req);
        if (res.ok) cache.put(req, res.clone());
        return res;
      })(),
    );
  }
});
