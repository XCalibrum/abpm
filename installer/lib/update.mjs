// SPDX-License-Identifier: LicenseRef-ABPM
// Aktualizacja zainstalowanej aplikacji z archiwum ZIP (plik albo adres): kopia kodu, konfiguracji i bazy,
// podmiana kodu, ponowna instalacja nowym instalatorem, a przy błędzie powrót do kopii.
import { spawn } from "node:child_process";
import { createHash } from "node:crypto";
import { closeSync, cpSync, existsSync, mkdirSync, mkdtempSync, openSync, readFileSync, readdirSync, renameSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { basename, join, resolve } from "node:path";
import { readEnv } from "./config.mjs";
import { ensureNode, requirement, withNodeOnPath } from "./node.mjs";
import * as service from "./service.mjs";
import { ROOT, capture, findPython, healthy } from "./system.mjs";

/** Katalogi z kodem, które aktualizacja podmienia w całości. */
export const CODE_DIRS = ["backend", "frontend", "bridge", "installer", "scripts", "docs", "infra", "offline"];
/** Elementy w katalogach kodu, których aktualizacja nie rusza (środowiska, dane robocze). */
export const KEEP = new Set([".venv", ".venv-openhands", "node_modules", "var"]);

const stamp = () => new Date().toISOString().replace(/[-:]/g, "").replace(/\..*/, "").replace("T", "-");

function copyDir(from, to) {
  mkdirSync(to, { recursive: true });
  for (const entry of readdirSync(from)) if (!KEEP.has(entry)) cpSync(join(from, entry), join(to, entry), { recursive: true });
}

function clearDir(dir) {
  if (!existsSync(dir)) return;
  for (const entry of readdirSync(dir)) if (!KEEP.has(entry)) rmSync(join(dir, entry), { recursive: true, force: true });
}

/** Plik bazy SQLite z adresu bazy albo null (PostgreSQL i inne bazy zewnętrzne). */
export function sqliteFile(databaseUrl) {
  const found = /^sqlite(?:\+aiosqlite)?:\/\/\/(.+)$/.exec(databaseUrl ?? "");
  return found ? found[1] : null;
}

/** Pliki baz SQLite do kopii: z konfiguracji i z bazy wybranej w Ustawieniach (`database.json`). `external`, gdy
 * aplikacja pracuje na bazie spoza tego komputera, której instalator nie kopiuje. */
export function databases(env) {
  const files = [sqliteFile(env.ABPM_DATABASE_URL)];
  let external = !files[0];
  const choice = env.ABPM_DATA_DIR ? join(env.ABPM_DATA_DIR, "database.json") : "";
  if (choice && existsSync(choice)) {
    try {
      const { kind, file } = JSON.parse(readFileSync(choice, "utf8"));
      external = kind !== "sqlite";
      files.push(file);
    } catch {
      external = true;
    }
  }
  return { files: [...new Set(files.filter(Boolean).map((f) => resolve(f)))], external };
}

/** Kopia kodu (katalogi i wskazane pliki główne), konfiguracji i (dla SQLite) bazy do `dest`. Zwraca opis kopii. */
export function backup(root, dest, env, topFiles = []) {
  mkdirSync(dest, { recursive: true });
  for (const dir of CODE_DIRS) if (existsSync(join(root, dir))) copyDir(join(root, dir), join(dest, "code", dir));
  for (const name of topFiles) if (existsSync(join(root, name))) cpSync(join(root, name), join(dest, "code", name));
  if (existsSync(join(root, "xbpm.env"))) cpSync(join(root, "xbpm.env"), join(dest, "xbpm.env"));
  const { files, external } = databases(env);
  files.forEach((file, i) => {
    for (const suffix of ["", "-wal", "-shm"]) if (existsSync(file + suffix)) cpSync(file + suffix, join(dest, `${dbName(i)}${suffix}`));
  });
  return { dest, database: external ? "external" : "sqlite" };
}

const dbName = (i) => (i ? `db${i + 1}` : "db");

/** Podmiana kodu: usuwa stare pliki (poza `KEEP`) i kopiuje nowe, więc nie zostają śmieci po usuniętych modułach. */
export function replaceCode(root, source) {
  for (const dir of CODE_DIRS) {
    clearDir(join(root, dir));
    if (existsSync(join(source, dir))) copyDir(join(source, dir), join(root, dir));
  }
  for (const entry of readdirSync(source, { withFileTypes: true })) {
    if (entry.isFile()) cpSync(join(source, entry.name), join(root, entry.name));
  }
}

/** Powrót do kopii: kod, konfiguracja i baza SQLite. */
export function restore(root, dest, env) {
  replaceCode(root, join(dest, "code"));
  if (existsSync(join(dest, "xbpm.env"))) cpSync(join(dest, "xbpm.env"), join(root, "xbpm.env"));
  databases(env).files.forEach((file, i) => {
    if (!existsSync(join(dest, dbName(i)))) return;
    for (const suffix of ["", "-wal", "-shm"]) {
      rmSync(file + suffix, { force: true });
      if (existsSync(join(dest, `${dbName(i)}${suffix}`))) cpSync(join(dest, `${dbName(i)}${suffix}`), file + suffix);
    }
  });
}

/** Plik lokalny albo pobranie z adresu do katalogu `dir`. Zwraca ścieżkę archiwum. */
export async function fetchArchive(from, dir) {
  if (!/^https?:\/\//i.test(from)) {
    const file = resolve(from);
    if (!existsSync(file)) throw Object.assign(new Error(file), { code: "no_file" });
    return file;
  }
  const target = join(dir, basename(new URL(from).pathname) || "xbpm.zip");
  const res = await fetch(from);
  if (!res.ok) throw Object.assign(new Error(`${from} (${res.status})`), { code: "download" });
  writeFileSync(target, Buffer.from(await res.arrayBuffer()));
  const sums = await fetch(`${from}.sha256`).catch(() => null);
  if (sums?.ok) writeFileSync(`${target}.sha256`, await sums.text());
  return target;
}

/** Suma kontrolna z pliku `<archiwum>.sha256` obok (jeśli jest). Zwraca true, false albo null, gdy nie ma sumy. */
export function checksumOk(archive) {
  const sidecar = `${archive}.sha256`;
  if (!existsSync(sidecar)) return null;
  const expected = readFileSync(sidecar, "utf8").trim().split(/\s+/)[0]?.toLowerCase();
  return createHash("sha256").update(readFileSync(archive)).digest("hex") === expected;
}

/** Rozpakowuje archiwum do `dir` i zwraca katalog z kodem (jedyny katalog najwyższego poziomu, zwykle `xbpm`). */
export function extract(archive, dir) {
  const python = findPython();
  if (!python) throw Object.assign(new Error("Python 3.12+"), { code: "no_python" });
  const code = "import sys,zipfile\nzipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])\n";
  const r = capture(python.command, [...python.args, "-c", code, archive, dir], { timeout: 600_000 });
  if (!r.ok) throw Object.assign(new Error(r.text), { code: "bad_archive" });
  const tops = readdirSync(dir);
  const top = tops.length === 1 && existsSync(join(dir, tops[0], "installer", "install.mjs")) ? join(dir, tops[0]) : dir;
  if (!existsSync(join(top, "installer", "install.mjs"))) throw Object.assign(new Error(archive), { code: "not_xbpm" });
  return top;
}

/** Paczka offline musi pasować do tego komputera. Zwraca null albo kod błędu. */
export function bundleProblem(source, python = findPython()) {
  const file = join(source, "offline", "manifest.json");
  if (!existsSync(file)) return null;
  const bundle = JSON.parse(readFileSync(file, "utf8"));
  const fits = bundle.platform === process.platform && bundle.arch === process.arch && python && python.version.split(".").slice(0, 2).join(".") === bundle.python;
  return fits ? null : "bundle_mismatch";
}

const dataDirOf = (env) => env.ABPM_DATA_DIR || join(ROOT, "backend", "var");

/** Etap i wynik aktualizacji dla aplikacji (backend czyta ten plik). Problem z zapisem nie przerywa aktualizacji. */
export function writeStatus(dir, status) {
  try {
    mkdirSync(dir, { recursive: true });
    const file = join(dir, "update-status.json");
    writeFileSync(`${file}.tmp`, JSON.stringify({ ...status, at: new Date().toISOString() }));
    renameSync(`${file}.tmp`, file);
  } catch {
    /* aplikacja pokaże wtedy tylko ogólny komunikat */
  }
}

const childInstall = (node) =>
  new Promise((done) => {
    const child = spawn(node, [join(ROOT, "installer", "install.mjs"), "--yes", "--cli"], { cwd: ROOT, env: withNodeOnPath(process.env, node), stdio: "inherit", windowsHide: true });
    child.on("close", (code) => done(code === 0));
    child.on("error", () => done(false));
  });

/**
 * Aktualizacja z archiwum. `say(key, vars)` wypisuje komunikaty. Zwraca kod wyjścia.
 * Nowy kod instaluje już nowy instalator (osobny proces), więc zmiany w krokach instalacji działają od razu.
 */
export async function runUpdate({ from, say }) {
  const env = readEnv();
  if (!env.XBPM_MODE) {
    say("cli.not_installed");
    return 1;
  }
  // zlecone z API: chwila, żeby odpowiedź HTTP i zapis w dzienniku audytu zdążyły dojść
  const delay = Number(process.env.XBPM_UPDATE_DELAY) || 0;
  if (delay) await new Promise((resolve) => setTimeout(resolve, delay));
  const work = mkdtempSync(join(tmpdir(), "xbpm-update-"));
  const report = (step) => writeStatus(dataDirOf(env), { state: "running", step });
  try {
    report("download");
    const archive = await fetchArchive(from, work);
    if (checksumOk(archive) === false) throw Object.assign(new Error(archive), { code: "checksum" });
    say("update.extract");
    report("extract");
    const source = extract(archive, join(work, "src"));
    const problem = bundleProblem(source);
    if (problem) throw Object.assign(new Error(archive), { code: problem });
    if (!existsSync(join(source, "offline", "manifest.json")) && !(await online())) throw Object.assign(new Error(archive), { code: "needs_internet" });
    // nowsze wydanie może wymagać nowszego Node: pobieramy go, zanim zatrzymamy działającą aplikację
    const required = requirement(source);
    const onDownload = () => {
      say("node.download", { min: required.min, current: process.versions.node });
      report("node");
    };
    const node = await ensureNode(required, { onDownload });

    const dest = join(dataDirOf(env), "backups", stamp());
    say("update.stopping");
    report("stopping");
    service.stop();
    say("update.backup", { dir: dest });
    const saved = backup(ROOT, dest, env, topFiles(source));
    if (saved.database === "external") say("update.external_db");

    say("update.replace");
    report("install");
    replaceCode(ROOT, source);
    if (await childInstall(node)) {
      say("update.done", { dir: dest });
      writeStatus(dataDirOf(env), { state: "done" });
      return 0;
    }
    say("update.failed");
    report("restore");
    service.stop();
    restore(ROOT, dest, env);
    const port = env.XBPM_PORT || "8100";
    const back = service.start() && (await healthy(`http://127.0.0.1:${port}/api/health`, 60));
    say(back ? "update.rolled_back" : "update.rollback_failed", { dir: dest });
    writeStatus(dataDirOf(env), { state: "failed", code: "install" });
    return 1;
  } catch (error) {
    say(`update.error.${error.code ?? "other"}`, { detail: error.message, min: error.min, current: error.current });
    writeStatus(dataDirOf(env), { state: "failed", code: error.code ?? "other", detail: error.message, min: error.min, current: error.current });
    return 1;
  } finally {
    rmSync(work, { recursive: true, force: true });
  }
}

const topFiles = (source) => readdirSync(source, { withFileTypes: true }).filter((e) => e.isFile()).map((e) => e.name);

async function online() {
  try {
    await fetch("https://pypi.org/simple/pip/", { method: "HEAD", signal: AbortSignal.timeout(3000) });
    return true;
  } catch {
    return false;
  }
}

/**
 * Aktualizacja w tle, niezależna od procesu, który ją zleca (API zatrzymuje się w jej trakcie).
 * Ten proces tylko startuje właściwy w nowej grupie i kończy się, więc nie ginie razem z usługą.
 */
export function detach(env, argv = process.argv) {
  const dir = dataDirOf(env);
  mkdirSync(dir, { recursive: true });
  // od razu, żeby aplikacja nie odczytała wyniku poprzedniej aktualizacji
  writeStatus(dir, { state: "running", step: "start" });
  const log = openSync(join(dir, "update.log"), "w");
  const args = argv.slice(1).filter((a) => a !== "--detach");
  const child = spawn(process.execPath, args, { cwd: ROOT, env: { ...process.env, XBPM_UPDATE_DELAY: "4000" }, detached: true, stdio: ["ignore", log, log], windowsHide: true });
  child.unref();
  closeSync(log);
  return 0;
}
