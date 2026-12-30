// SPDX-License-Identifier: LicenseRef-ABPM
// Node.js dla XBPM: wymagana wersja (installer/node.json) i przenośne kopie w runtime/. Node z systemu zostaje bez zmian.
// Ten plik musi działać także na starszym Node niż wymagany, bo to on doinstalowuje nowszy.
import { createHash } from "node:crypto";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, renameSync, rmSync, writeFileSync } from "node:fs";
import { delimiter, dirname, join } from "node:path";
import { ROOT, WINDOWS, capture, versionAtLeast } from "./system.mjs";

const DIST = "https://nodejs.org/dist";

/** Wymagana wersja: `min` (np. "20.0") i linia `download` do pobrania. `root` może wskazywać nowe, rozpakowane wydanie. */
export function requirement(root = ROOT) {
  try {
    const { min, download } = JSON.parse(readFileSync(join(root, "installer", "node.json"), "utf8"));
    return { min, download };
  } catch {
    return null;
  }
}

export function satisfies(version, min) {
  const [major, minor] = min.split(".").map(Number);
  return versionAtLeast(version, major, minor || 0);
}

export const nodeIn = (dir, windows = WINDOWS) => (windows ? join(dir, "node.exe") : join(dir, "bin", "node"));

const versionOf = (exe) => {
  const r = capture(exe, ["--version"]);
  return r.ok ? r.text.replace(/^v/, "") : null;
};

/** Kopia Node z runtime/ (katalogi `node` i `node-v*`) spełniająca wymaganie, najnowsza. Albo null. */
export function ownNode(root, min, { windows = WINDOWS, probe = versionOf } = {}) {
  let names = [];
  try {
    names = readdirSync(join(root, "runtime")).filter((n) => n === "node" || n.startsWith("node-v"));
  } catch {
    return null;
  }
  const found = names
    .map((name) => nodeIn(join(root, "runtime", name), windows))
    .filter((exe) => existsSync(exe))
    .map((exe) => ({ exe, version: probe(exe) }))
    .filter((n) => n.version && satisfies(n.version, min))
    .sort((a, b) => b.version.localeCompare(a.version, "en", { numeric: true }));
  return found[0]?.exe ?? null;
}

/** Node z PATH spełniający wymaganie (np. właśnie zainstalowany przez administratora) albo null. */
export function systemNode(min, { path = process.env.PATH ?? process.env.Path ?? "", windows = WINDOWS, probe = versionOf } = {}) {
  for (const dir of path.split(delimiter).filter(Boolean)) {
    const exe = join(dir, windows ? "node.exe" : "node");
    if (!existsSync(exe)) continue;
    const version = probe(exe);
    if (version && satisfies(version, min)) return exe;
  }
  return null;
}

/** Zmienne środowiska z katalogiem tego Node na początku PATH (npm i backend biorą wtedy ten sam). */
export function withNodeOnPath(env, exe) {
  // na Windows klucz bywa zapisany jako "Path"
  const key = Object.keys(env).find((k) => k.toUpperCase() === "PATH") ?? "PATH";
  const dir = dirname(exe);
  const rest = (env[key] ?? "").split(delimiter).filter((p) => p && p !== dir);
  return { ...env, [key]: [dir, ...rest].join(delimiter) };
}

async function get(url, fetcher) {
  const res = await fetcher(url, { signal: AbortSignal.timeout(300_000) });
  if (!res.ok) throw new Error(`${url} (${res.status})`);
  return Buffer.from(await res.arrayBuffer());
}

function unpack(archive, dir) {
  const windows = archive.endsWith(".zip");
  // tar z Windows 10+ rozpakowuje też ZIP
  const tar = windows ? join(process.env.SystemRoot ?? "C:\\Windows", "System32", "tar.exe") : "tar";
  const r = capture(tar, [windows ? "-xf" : "-xzf", archive, "-C", dir], { timeout: 600_000 });
  if (!r.ok) throw new Error(r.text || archive);
}

/**
 * Pobiera najnowszy Node z linii `line` do runtime/node-vX.Y.Z (suma SHA-256). Osobny katalog, bo na Windows nie da się
 * podmienić node.exe, na którym coś właśnie działa. Zwraca ścieżkę programu.
 */
export async function downloadNode(root, line, { fetcher = fetch, extract = unpack, platform = process.platform, arch = process.arch } = {}) {
  const os = platform === "win32" ? "win" : platform;
  const ext = platform === "win32" ? "zip" : "tar\\.gz";
  const base = `${DIST}/latest-v${line}.x`;
  const sums = (await get(`${base}/SHASUMS256.txt`, fetcher)).toString("utf8");
  const match = new RegExp(`^([0-9a-f]{64})\\s+((node-v[\\d.]+)-${os}-${arch}\\.${ext})\\s*$`, "m").exec(sums);
  if (!match) throw new Error(`Node.js ${line}: ${os}-${arch}`);
  const [, hash, file, version] = match;
  const runtime = join(root, "runtime");
  const target = join(runtime, version);
  const exe = nodeIn(target, platform === "win32");
  if (existsSync(exe)) return exe;
  mkdirSync(runtime, { recursive: true });
  const work = mkdtempSync(join(runtime, "download-"));
  try {
    const data = await get(`${base}/${file}`, fetcher);
    if (createHash("sha256").update(data).digest("hex") !== hash) throw new Error(`SHA-256: ${file}`);
    const archive = join(work, file);
    writeFileSync(archive, data);
    extract(archive, work);
    rmSync(target, { recursive: true, force: true });
    renameSync(join(work, file.replace(/\.(zip|tar\.gz)$/, "")), target);
    return exe;
  } finally {
    rmSync(work, { recursive: true, force: true });
  }
}

/**
 * Program Node spełniający wymaganie: bieżący, wcześniej pobrany, z PATH albo właśnie pobrany. Błąd ma `code: "node_old"`.
 * `onDownload` woła się tuż przed pobieraniem.
 */
export async function ensureNode(required, { root = ROOT, current = { exe: process.execPath, version: process.versions.node }, onDownload = () => {}, find = ownNode, system = systemNode, download = downloadNode } = {}) {
  if (!required || satisfies(current.version, required.min)) return current.exe;
  const fail = (detail) => Object.assign(new Error(detail), { code: "node_old", min: required.min, current: current.version });
  const ready = find(root, required.min) ?? system(required.min);
  if (ready) return ready;
  onDownload();
  let exe;
  try {
    exe = await download(root, required.download);
  } catch (error) {
    throw fail(error.message);
  }
  if (find(root, required.min) === null) throw fail(exe);
  return exe;
}

/** Praca ze źródeł (npm run): tu niczego nie instalujemy, tylko czytelny komunikat. */
export function requireNode(root = ROOT, version = process.versions.node) {
  const required = requirement(root);
  if (required && !satisfies(version, required.min)) {
    console.error(`XBPM wymaga Node.js ${required.min} lub nowszego, a działa ${version}. Zainstaluj nowszy z https://nodejs.org i uruchom ponownie.`);
    process.exit(1);
  }
}
