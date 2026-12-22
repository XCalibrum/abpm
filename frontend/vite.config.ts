// SPDX-License-Identifier: LicenseRef-ABPM
import { fileURLToPath, URL } from "node:url";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";
import type { Plugin } from "vite";

/** XBPM Desktop jako PWA leży w public/desktop (kopia z xbpm-desktop, scripts/sync-desktop-pwa.mjs): w trybie
 * deweloperskim jego adresy bez pliku (/desktop/) dostają jego własny index.html, nie stronę XBPM. W produkcji robi to nginx. */
function desktopPwa(): Plugin {
  return {
    name: "xbpm-desktop-pwa",
    configureServer(server) {
      server.middlewares.use((req, _res, next) => {
        const path = (req.url ?? "").split("?")[0] ?? "";
        if (path.startsWith("/desktop/") && !/\.[a-z0-9]+$/i.test(path)) req.url = "/desktop/index.html" + (req.url?.slice(path.length) ?? "");
        next();
      });
    },
  };
}

export default defineConfig({
  plugins: [react(), desktopPwa()],
  resolve: {
    alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) },
  },
  server: {
    // własne porty, by XBPM działał obok xbpm (8000/5173); scripts/dev.mjs przekazuje zmienne
    port: Number(process.env.ABPM_WEB_PORT ?? 5180),
    strictPort: true,
    // obca strona nie czyta odpowiedzi serwera deweloperskiego (bez logowania API ma prawa administratora),
    // a obca domena wskazująca na ten komputer (DNS rebinding) dostaje odmowę: tylko adresy lokalne
    cors: false,
    allowedHosts: ["localhost", "127.0.0.1"],
    proxy: {
      "/api": {
        target: `http://127.0.0.1:${process.env.ABPM_API_PORT ?? 8100}`,
        // API zerwało odpowiedź w trakcie (np. strumień na żywo przy restarcie węzła): zrywamy też połączenie
        // przeglądarki, inaczej czekałaby na martwym strumieniu zamiast połączyć się ponownie
        configure: (proxy) => {
          proxy.on("proxyRes", (proxyRes, _req, res) => {
            proxyRes.on("close", () => {
              if (!proxyRes.complete) res.destroy();
            });
          });
        },
      },
      // metadane OAuth dla aplikacji zewnętrznych (RFC 8414): aplikacja zna tylko adres XBPM
      "/.well-known/oauth-authorization-server": { target: `http://127.0.0.1:${process.env.ABPM_API_PORT ?? 8100}` },
    },
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
    css: false,
  },
});
