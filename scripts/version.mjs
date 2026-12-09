// SPDX-License-Identifier: LicenseRef-ABPM
// Wersjonowanie z liczby commitów (backend/app/versions.json). Co 10 commitów rośnie trzecia liczba, co 100 druga,
// co 1000 pierwsza (commit 0 = 0.0.1, 10 = 0.0.2, 100 = 0.1.1, 1000 = 1.0.1).
//   node scripts/version.mjs            pokaż bieżącą wersję i stan
//   node scripts/version.mjs check      czy próg bieżącego (lub następnego) commita ma wpis w historii
//   node scripts/version.mjs stamp --pl "co się zmieniło" --en "what changed"
// `stamp` dopisuje wpis dla progu, który ma właśnie powstać, i robi się go tuż przed commitem na progu
// (commit numer 10, 20, 30 itd.). Zasada dla agentów: docs/AGENT-COMMON.md §1 pkt 9.
import { spawnSync } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const file = join(root, "backend", "app", "versions.json");
const STEP = 10;

export const versionFor = (commits) => {
  const n = commits + STEP;
  return `${Math.floor(n / 1000)}.${Math.floor((n % 1000) / 100)}.${Math.floor((n % 100) / STEP)}`;
};

/** Próg, który obejmuje commit o numerze `next` (liczba commitów po jego wykonaniu). */
export const milestone = (next) => Math.floor(next / STEP) * STEP;

const git = (...args) => spawnSync("git", args, { cwd: root, encoding: "utf8" });
const count = () => Number.parseInt(git("rev-list", "--count", "HEAD").stdout.trim(), 10);
const load = () => JSON.parse(readFileSync(file, "utf8"));
const arg = (name) => {
  const i = process.argv.indexOf(`--${name}`);
  return i > 0 ? process.argv[i + 1] : undefined;
};

function main() {
  const mode = process.argv[2] ?? "show";
  const data = load();
  const have = new Set(data.history.map((e) => e.commits));
  const done = count();
  // commit, który właśnie powstaje, ma numer done + 1
  const needed = milestone(done + 1);
  if (mode === "show") {
    const last = Math.max(...have);
    console.log(`Wersja ${versionFor(last)} (próg ${last}), commitów w historii: ${done}.`);
    console.log(have.has(needed) ? "Wpis dla bieżącego progu jest." : `Brakuje wpisu dla progu ${needed} (${versionFor(needed)}).`);
    return 0;
  }
  if (mode === "check") {
    for (let m = 0; m <= needed; m += STEP) {
      if (!have.has(m)) {
        console.error(`Brak wpisu w backend/app/versions.json dla progu ${m} (wersja ${versionFor(m)}). Dopisz: node scripts/version.mjs stamp --pl "..." --en "..."`);
        return 1;
      }
    }
    const bad = data.history.filter((e) => !e.pl?.trim() || !e.en?.trim());
    if (bad.length) {
      console.error(`Wpis ${bad[0].commits} nie ma opisu po polsku i po angielsku.`);
      return 1;
    }
    return 0;
  }
  if (mode === "stamp") {
    const pl = arg("pl")?.trim();
    const en = arg("en")?.trim();
    if (!pl || !en) {
      console.error('Podaj opis po polsku i angielsku: --pl "..." --en "..."');
      return 1;
    }
    if (have.has(needed)) {
      console.error(`Próg ${needed} (${versionFor(needed)}) ma już wpis.`);
      return 1;
    }
    data.history.push({ commits: needed, date: new Date().toISOString().slice(0, 10), pl, en });
    data.history.sort((a, b) => a.commits - b.commits);
    writeFileSync(file, `${JSON.stringify(data, null, 2)}\n`);
    console.log(`Dopisano wersję ${versionFor(needed)} (próg ${needed}).`);
    return 0;
  }
  console.error("Użycie: version.mjs [show|check|stamp]");
  return 1;
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) process.exit(main());
