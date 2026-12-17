// SPDX-License-Identifier: LicenseRef-ABPM
// Paczki XBPM do wydania: zwykła (kod z ostatniego commita i zbudowany interfejs) oraz offline (do tego koła Pythona
// backendu i OpenHands).
// Budujesz ją na komputerze z internetem, tym samym systemem i tą samą wersją Pythona (major.minor) co serwer klienta.
//   node scripts/pack-offline.mjs            wynik: dist-offline/xbpm-<wersja>[-offline]-<system>-<arch>.zip (+ .sha256)
// Instalacja: rozpakuj ZIP na serwerze i uruchom install.cmd / install.sh. Aktualizacja: `--update --from plik.zip`.
import { spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { copyFileSync, existsSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { findPython, npm, run } from "../installer/lib/system.mjs";
import { versionFor } from "./version.mjs";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const offline = join(root, "offline");
const wheels = join(offline, "wheels");
const backend = join(root, "backend");
const log = (line) => console.log(line);

const python = findPython();
if (!python) throw new Error("Python 3.12+ jest potrzebny do zbudowania paczki");
const commits = Number.parseInt(spawnSync("git", ["rev-list", "--count", "HEAD"], { cwd: root, encoding: "utf8" }).stdout.trim(), 10);
const version = versionFor(commits);
// XBPM_PLAIN_FOR=darwin-arm64: tylko zwykła paczka dla innego systemu (bez kół Pythona, więc nie zależy od tego komputera)
const plainFor = process.env.XBPM_PLAIN_FOR || "";
const pythonTag = python.version.split(".").slice(0, 2).join(".");

rmSync(offline, { recursive: true, force: true });
mkdirSync(wheels, { recursive: true });

log("Interfejs");
await npm([existsSync(join(root, "frontend", "package-lock.json")) ? "ci" : "install", "--no-audit", "--no-fund"], { cwd: join(root, "frontend"), log });
await npm(["run", "build"], { cwd: join(root, "frontend"), log });

if (!plainFor) log("Koła Pythona");
const download = (...args) => run(python.command, [...python.args, "-m", "pip", "download", "--disable-pip-version-check", "-d", wheels, ...args], { cwd: backend, log });
if (!plainFor) {
  await download("setuptools>=75", "wheel", "pip"); // narzędzia budowania, bo `pip install -e .` buduje projekt
  await download(".");
  await download("-r", "openhands_worker/requirements.txt");
}
const loose = readdirSync(wheels).filter((name) => !name.endsWith(".whl"));
if (loose.length) log(`Uwaga: pakiety bez gotowego koła (instalacja offline zbuduje je ze źródeł): ${loose.join(", ")}`);

writeFileSync(
  join(offline, "manifest.json"),
  `${JSON.stringify({ version, commits, platform: process.platform, arch: process.arch, python: pythonTag, built: new Date().toISOString() }, null, 2)}\n`,
);

log("Archiwum");
// kod z ostatniego commita (spójny stan), do tego zbudowany interfejs, a w paczce offline także koła
if (spawnSync("git", ["status", "--porcelain"], { cwd: root, encoding: "utf8" }).stdout.trim()) log("Uwaga: są niezacommitowane zmiany, paczka zawiera tylko stan z ostatniego commita.");
const out = join(root, "dist-offline");
mkdirSync(out, { recursive: true });
const system = plainFor || `${process.platform}-${process.arch}`;
const web = listFiles(join(root, "frontend", "dist"));
const marker = join(root, "frontend", "dist", "prebuilt.json");
// zwykła paczka (biblioteki z internetu, do niej prowadzi strona pobierania) i offline (z OpenHands w środku)
writeFileSync(marker, `${JSON.stringify({ version })}\n`);
await archive(`xbpm-${version}-${system}`, `xbpm-${system}`, [...web, "frontend/dist/prebuilt.json"]);
rmSync(marker);
if (!plainFor) await archive(`xbpm-${version}-offline-${system}`, `xbpm-offline-${system}`, [...web, ...listFiles(offline)]);

/** ZIP z kodem i plikami `extra`, suma SHA-256 i kopia bez numeru wersji (releases/latest/download/<nazwa>). */
async function archive(name, latest, extra) {
  const zip = join(out, `${name}.zip`);
  rmSync(zip, { force: true });
  const archived = spawnSync("git", ["archive", "--format=zip", "--prefix=xbpm/", "-o", zip, "HEAD"], { cwd: root, encoding: "utf8" });
  if (archived.status !== 0) throw new Error(archived.stderr);
  const list = join(out, `${name}.list`);
  writeFileSync(list, extra.join("\n"));
  const code = "import sys,zipfile\nz=zipfile.ZipFile(sys.argv[1],'a',zipfile.ZIP_DEFLATED)\nfor f in open(sys.argv[3],encoding='utf-8').read().split('\\n'):\n    z.write(sys.argv[2]+'/'+f,'xbpm/'+f)\nz.close()\n";
  await run(python.command, [...python.args, "-c", code, zip, root.replaceAll("\\", "/"), list], { log });
  rmSync(list);
  const sum = createHash("sha256").update(readFileSync(zip)).digest("hex");
  writeFileSync(`${zip}.sha256`, `${sum}  ${name}.zip\n`);
  copyFileSync(zip, join(out, `${latest}.zip`));
  writeFileSync(join(out, `${latest}.zip.sha256`), `${sum}  ${latest}.zip\n`);
  log(`Gotowe: ${zip}\nSHA-256: ${sum}`);
}

function listFiles(dir) {
  const found = [];
  const walk = (current) => {
    for (const entry of readdirSync(current, { withFileTypes: true })) {
      const path = join(current, entry.name);
      if (entry.isDirectory()) walk(path);
      else found.push(path.slice(root.length + 1).replaceAll("\\", "/"));
    }
  };
  walk(dir);
  return found;
}
