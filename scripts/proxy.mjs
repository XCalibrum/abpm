// SPDX-License-Identifier: LicenseRef-ABPM
// Lokalny reverse proxy HTTP dla trybu dwuwęzłowego: jeden stały adres API, ruch trafia do aktywnego węzła.
// Strumienie (SSE) przechodzą bez buforowania; liczymy żądania w toku, żeby stary węzeł można było wyłączyć
// dopiero po ich zakończeniu. Gdy żaden węzeł nie odpowiada — uczciwy błąd 503 (bez zmyślonych wyników).
import { createServer, request } from "node:http";

export const UNAVAILABLE = {
  error: { code: "api_unavailable", message: "API jest chwilowo niedostępne — trwa przeładowanie albo serwer nie działa.", issues: [] },
};

export function createProxy({ getTarget, host = "127.0.0.1" }) {
  const inflight = new Map(); // port → liczba żądań w toku
  const track = (port, delta) => inflight.set(port, (inflight.get(port) ?? 0) + delta);

  function unavailable(res) {
    if (res.headersSent) return void res.destroy();
    res.writeHead(503, { "Content-Type": "application/json", "Retry-After": "2" });
    res.end(JSON.stringify(UNAVAILABLE));
  }

  const server = createServer((req, res) => {
    const port = getTarget();
    if (!port) return unavailable(res);
    track(port, 1);
    let released = false;
    const release = () => {
      if (!released) {
        released = true;
        track(port, -1);
      }
    };
    const upstream = request({ host, port, path: req.url, method: req.method, headers: req.headers }, (up) => {
      res.writeHead(up.statusCode ?? 502, up.headers);
      up.pipe(res);
      up.on("end", release);
      // węzeł padł w trakcie odpowiedzi (np. strumień SSE): zrywamy też połączenie klienta,
      // inaczej przeglądarka czekałaby bez końca na martwym strumieniu i nie połączyła się ponownie
      up.on("error", () => {
        release();
        res.destroy();
      });
      up.on("close", () => {
        if (!up.complete) res.destroy();
      });
    });
    upstream.on("error", () => {
      release();
      unavailable(res);
    });
    res.on("close", () => {
      release();
      upstream.destroy();
    });
    req.pipe(upstream);
  });

  return {
    server,
    inflight: (port) => inflight.get(port) ?? 0,
    listen: (port) => new Promise((resolve) => server.listen(port, host, resolve)),
    close: () => new Promise((resolve) => (server.closeAllConnections?.(), server.close(resolve))),
  };
}
