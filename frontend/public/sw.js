// SPDX-License-Identifier: LicenseRef-ABPM
// Service worker XBPM (PWA). Zasada: dane nigdy nie trafiają do pamięci podręcznej, tylko powłoka aplikacji
// (pliki z /assets/ mają skrót w nazwie, więc są niezmienne). Zapytania do /api oraz obce źródła omijamy.
const CACHE = "xbpm-shell-v1";
const OFFLINE = `<!doctype html><html lang="pl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>XBPM</title><style>body{font:16px system-ui,sans-serif;display:grid;place-items:center;min-height:90vh;margin:0;color:#1f2937;background:#fff}div{max-width:26rem;text-align:center;padding:1rem;line-height:1.5}button{margin-top:1rem;font:inherit;padding:.6rem 1.2rem;border-radius:.6rem;border:0;background:#2563eb;color:#fff}</style></head><body><div><h1>XBPM</h1><p>Brak połączenia z serwerem. Sprawdź sieć i spróbuj ponownie.</p><p lang="en">No connection to the server. Check your network and try again.</p><button onclick="location.reload()">Odśwież / Reload</button></div></body></html>`;

self.addEventListener("install", () => self.skipWaiting());

self.addEventListener("activate", (event) => {
  event.waitUntil(
    (async () => {
      // tylko własne stare pamięci: worker XBPM Desktop (/desktop/) ma swoją i jej nie ruszamy
      for (const key of await caches.keys()) if (key.startsWith("xbpm-shell-") && key !== CACHE) await caches.delete(key);
      await self.clients.claim();
    })(),
  );
});

self.addEventListener("message", (event) => {
  if (event.data === "skipWaiting") self.skipWaiting();
});

function ours(url) {
  if (url.origin !== self.location.origin) return false;
  const p = url.pathname;
  // API, metadane OAuth i druga aplikacja (/desktop/ ma własny worker) nie są naszą powłoką
  return !(p.startsWith("/api/") || p.startsWith("/.well-known/") || p.startsWith("/desktop/") || p.startsWith("/public/page/") || p === "/sw.js");
}

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (!ours(url)) return;

  if (req.mode === "navigate") {
    // strona: zawsze świeża z sieci, z powłoką z pamięci, gdy sieci nie ma
    event.respondWith(
      (async () => {
        try {
          const res = await fetch(req);
          if (res.ok && res.headers.get("content-type")?.includes("text/html")) {
            (await caches.open(CACHE)).put("/index.html", res.clone());
          }
          return res;
        } catch {
          const cached = await caches.match("/index.html");
          return cached ?? new Response(OFFLINE, { status: 503, headers: { "Content-Type": "text/html; charset=utf-8" } });
        }
      })(),
    );
    return;
  }

  if (url.pathname.startsWith("/assets/") || url.pathname.startsWith("/icons/")) {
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
