// SPDX-License-Identifier: LicenseRef-ABPM
// Kopiuje zbudowaną wersję przeglądarkową XBPM Desktop (PWA) z repozytorium xbpm-desktop do frontendu XBPM,
// który serwuje ją pod /desktop/, oraz do mostu (bridge), który serwuje ją pod swoim adresem. Najpierw w xbpm-desktop: `npm run build:web`.
// Użycie: node scripts/sync-desktop-pwa.mjs [katalog dist-web]
import { cpSync, existsSync, readFileSync, rmSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const from = resolve(process.argv[2] ?? resolve(root, "../xbpm-desktop/dist-web"));
const targets = [resolve(root, "frontend/public/desktop"), resolve(root, "bridge/abpm_bridge/static/desktop")];
const to = targets[0];

if (!existsSync(resolve(from, "index.html"))) {
  console.error(`Brak ${from}/index.html. Zbuduj najpierw: cd ../xbpm-desktop && npm run build:web`);
  process.exit(1);
}
for (const dir of targets) {
  rmSync(dir, { recursive: true, force: true });
  cpSync(from, dir, { recursive: true });
}
const html = readFileSync(resolve(to, "index.html"), "utf8");
if (!html.includes('/desktop/')) {
  console.error("index.html nie ma podstawy /desktop/, to nie jest wersja przeglądarkowa XBPM Desktop.");
  process.exit(1);
}
console.log(`Skopiowano ${from} do ${targets.join(" i ")}`);
