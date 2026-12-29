// SPDX-License-Identifier: LicenseRef-ABPM
// Service worker kiosku XBPM (zakres /kiosk/). Niczego nie zapisuje w pamięci podręcznej: dane i pliki zawsze idą
// z sieci. Jedyne zadanie: gdy tablet włączy się bez sieci, pokazać czytelny komunikat i samemu spróbować ponownie.
const OFFLINE = `<!doctype html><html lang="pl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="refresh" content="5"><title>Brak połączenia</title><style>body{font:18px system-ui,sans-serif;display:grid;place-items:center;min-height:90vh;margin:0;color:#1f2937;background:#fff}div{max-width:28rem;text-align:center;padding:1rem;line-height:1.5}</style></head><body><div role="status"><p>Brak połączenia z siecią. Łączę ponownie sam, nic nie trzeba robić.</p><p lang="en">No network connection. Reconnecting automatically, nothing to do.</p></div></body></html>`;

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (event) => event.waitUntil(self.clients.claim()));

self.addEventListener("fetch", (event) => {
  if (event.request.mode !== "navigate") return;
  event.respondWith(
    fetch(event.request).catch(() => new Response(OFFLINE, { status: 503, headers: { "Content-Type": "text/html; charset=utf-8" } })),
  );
});
