// SPDX-License-Identifier: LicenseRef-ABPM
// Kreator w przeglądarce: serwer tylko na 127.0.0.1, dostęp z jednorazowym tokenem z adresu.
import { randomBytes, timingSafeEqual } from "node:crypto";
import { readFileSync } from "node:fs";
import { createServer } from "node:http";
import { join } from "node:path";
import { validate } from "./lib/config.mjs";
import { checks, install, plan } from "./lib/steps.mjs";
import { TEXTS } from "./lib/texts.mjs";
import { ROOT, openBrowser } from "./lib/system.mjs";

const ui = join(ROOT, "installer", "ui");
const FILES = {
  "/": [join(ui, "index.html"), "text/html; charset=utf-8"],
  "/ui.js": [join(ui, "ui.js"), "text/javascript; charset=utf-8"],
  "/ui.css": [join(ui, "ui.css"), "text/css; charset=utf-8"],
  "/logo.png": [join(ROOT, "frontend", "public", "logo.png"), "image/png"],
};
const HEADERS = {
  "Cache-Control": "no-store",
  "X-Content-Type-Options": "nosniff",
  "Referrer-Policy": "no-referrer",
  "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
};

async function body(req) {
  let text = "";
  for await (const chunk of req) {
    text += chunk;
    if (text.length > 100_000) throw new Error("too large");
  }
  return JSON.parse(text || "{}");
}

/** Tylko znane pola i typy z wartości domyślnych. */
export function merge(base, input) {
  const config = { ...base };
  for (const [key, value] of Object.entries(base)) {
    if (!(key in input)) continue;
    if (typeof value === "number") config[key] = Number(input[key]);
    else if (typeof value === "boolean") config[key] = input[key] === true;
    else config[key] = String(input[key]);
  }
  return config;
}

export function createInstallerServer({ defaults, lang, upgrade, token, services = { checks, install }, onQuit = () => {} }) {
  const state = { running: false, events: [], result: null, error: null };
  const expected = Buffer.from(token);
  const allowed = (req) => {
    const given = Buffer.from(String(req.headers["x-installer-token"] ?? ""));
    return given.length === expected.length && timingSafeEqual(given, expected);
  };
  const send = (res, status, data) => {
    res.writeHead(status, { ...HEADERS, "Content-Type": "application/json" });
    res.end(JSON.stringify(data));
  };

  return createServer(async (req, res) => {
    try {
      // obca strona nie dostanie się przez podmianę DNS na 127.0.0.1
      if (!/^(127\.0\.0\.1|localhost)(:\d+)?$/.test(req.headers.host ?? "")) return send(res, 403, {});
      const url = new URL(req.url, "http://localhost");
      if (req.method === "GET" && FILES[url.pathname]) {
        const [file, type] = FILES[url.pathname];
        res.writeHead(200, { ...HEADERS, "Content-Type": type });
        return res.end(readFileSync(file));
      }
      if (!url.pathname.startsWith("/api/")) return send(res, 404, {});
      if (!allowed(req)) return send(res, 401, {});
      if (req.method === "GET" && url.pathname === "/api/state") {
        return send(res, 200, { texts: TEXTS, lang, upgrade, checks: services.checks(), config: defaults, running: state.running });
      }
      if (req.method === "GET" && url.pathname === "/api/progress") {
        const since = Number(url.searchParams.get("since")) || 0;
        return send(res, 200, { events: state.events.slice(since, since + 500), running: state.running, result: state.result, error: state.error });
      }
      if (req.method !== "POST") return send(res, 405, {});
      if (url.pathname === "/api/quit") {
        if (state.running) return send(res, 409, {});
        send(res, 200, {});
        return onQuit(state.result ? 0 : 1);
      }
      const config = merge(defaults, await body(req));
      const errors = validate(config);
      if (url.pathname === "/api/validate") return send(res, 200, { errors, plan: plan(config) });
      if (url.pathname === "/api/install") {
        if (state.running) return send(res, 409, {});
        if (errors.length) return send(res, 422, { errors });
        Object.assign(state, { running: true, events: [], result: null, error: null });
        services
          .install(config, (event) => state.events.push(event))
          .then((result) => {
            state.result = result;
          })
          .catch((error) => {
            state.error = { code: error.code ?? null, port: error.port ?? null, message: error.message };
          })
          .finally(() => {
            state.running = false;
          });
        return send(res, 202, { plan: plan(config) });
      }
      return send(res, 404, {});
    } catch (error) {
      return send(res, 400, { message: error.message });
    }
  });
}

export function runWeb(config, { lang, upgrade, open = true, port = 0 }) {
  const token = randomBytes(24).toString("base64url");
  return new Promise((resolve) => {
    const server = createInstallerServer({
      defaults: config,
      lang,
      upgrade,
      token,
      onQuit: (code) => {
        server.close();
        server.closeAllConnections();
        resolve(code);
      },
    });
    server.listen(port, "127.0.0.1", () => {
      const url = `http://127.0.0.1:${server.address().port}/#${token}`;
      console.log(TEXTS[lang]["cli.open"].replace("{url}", url));
      if (open) openBrowser(url);
    });
  });
}
