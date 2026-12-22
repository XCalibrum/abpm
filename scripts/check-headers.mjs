// SPDX-License-Identifier: LicenseRef-ABPM
// Sprawdza, czy pliki źródłowe mają nagłówek licencji. `node scripts/check-headers.mjs --fix` dopisuje brakujące.
import { execFileSync } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const TAG = "SPDX-License-Identifier: LicenseRef-ABPM";
const STYLES = [
  [/\.py$/, (t) => `# ${t}`],
  [/\.(ts|tsx|mjs|js)$/, (t) => `// ${t}`],
  [/\.css$/, (t) => `/* ${t} */`],
];

// zbudowane kopie XBPM Desktop (PWA) z innego repozytorium: to wynik budowania, nie nasz kod źródłowy
const COPIES = ["frontend/public/desktop/", "bridge/abpm_bridge/static/desktop/"];

// także pliki jeszcze niedodane do gita (ale nie ignorowane)
const files = execFileSync("git", ["ls-files", "-z", "--cached", "--others", "--exclude-standard"], { cwd: ROOT, encoding: "utf8" })
  .split("\0")
  .filter((file) => file && !COPIES.some((prefix) => file.startsWith(prefix)));

const fix = process.argv.includes("--fix");
const missing = [];
for (const file of files) {
  const style = STYLES.find(([pattern]) => pattern.test(file));
  if (!style) continue;
  let text;
  try {
    text = readFileSync(resolve(ROOT, file), "utf8");
  } catch {
    continue; // plik usunięty, ale jeszcze w indeksie
  }
  if (!text.trim() || text.split("\n", 3).some((line) => line.includes(TAG))) continue;
  missing.push(file);
  if (!fix) continue;
  const eol = text.includes("\r\n") ? "\r\n" : "\n";
  const header = style[1](TAG) + eol;
  const bom = text.startsWith("﻿") ? "﻿" : "";
  const body = text.slice(bom.length);
  const shebang = body.startsWith("#!") ? body.slice(0, body.indexOf("\n") + 1) : "";
  writeFileSync(resolve(ROOT, file), bom + shebang + header + body.slice(shebang.length));
}

if (missing.length && !fix) {
  console.error(`Brak nagłówka licencji (${missing.length}), uruchom: node scripts/check-headers.mjs --fix`);
  for (const file of missing.slice(0, 20)) console.error(`  ${file}`);
  process.exit(1);
}
console.log(fix ? `Dopisano nagłówki: ${missing.length}` : "Nagłówki licencji w porządku.");
