// SPDX-License-Identifier: LicenseRef-ABPM
// Zainstalowana aplikacja: czyta xbpm.env, w razie potrzeby przebudowuje UI (po aktualizacji), migruje bazę
// i pilnuje procesów API oraz mostu. Dziennik w <katalog danych>/xbpm.log.
import { spawn, spawnSync } from "node:child_process";
import { createWriteStream, existsSync, mkdirSync, readdirSync, renameSync, rmSync, statSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { readEnv } from "./lib/config.mjs";
import { withNodeOnPath } from "./lib/node.mjs";
import { PID_FILE } from "./lib/service.mjs";
import { ROOT, venvPython } from "./lib/system.mjs";

const config = readEnv();
if (!config.XBPM_MODE) {
  console.error("Brak xbpm.env. Najpierw uruchom instalator: node installer/install.mjs");
  process.exit(1);
}
// backend szuka "node" w PATH (autostart, aktualizacja), a przenośny po restarcie komputera w nim nie jest
const env = withNodeOnPath({ ...process.env, ...config, PYTHONUTF8: "1", PYTHONUNBUFFERED: "1" }, process.execPath);
const bridgeOnly = config.XBPM_MODE === "bridge";
const backend = join(ROOT, "backend");
const frontend = join(ROOT, "frontend");
const bridge = join(ROOT, "bridge");
const python = venvPython(join(bridgeOnly ? bridge : backend, ".venv"));

const logDir = bridgeOnly ? ROOT : config.ABPM_DATA_DIR;
mkdirSync(logDir, { recursive: true });
const logFile = join(logDir, "xbpm.log");
if (existsSync(logFile) && statSync(logFile).size > 10 * 1024 * 1024) renameSync(logFile, `${logFile}.1`);
const logStream = createWriteStream(logFile, { flags: "a" });
function write(chunk) {
  logStream.write(chunk);
  if (process.stdout.isTTY) process.stdout.write(chunk);
}
const note = (message) => write(`${new Date().toISOString()} ${message}\n`);

const children = new Set();
let stopping = false;

function stop(code = 0) {
  if (stopping) return;
  stopping = true;
  for (const child of children) {
    if (process.platform === "win32") spawnSync("taskkill", ["/pid", String(child.pid), "/T", "/F"], { stdio: "ignore" });
    else child.kill("SIGTERM");
  }
  rmSync(PID_FILE, { force: true });
  setTimeout(() => process.exit(code), 1500);
}

function once(command, args, cwd) {
  return new Promise((resolve) => {
    const child = spawn(command, args, { cwd, env, windowsHide: true, stdio: ["ignore", "pipe", "pipe"] });
    child.stdout.on("data", write);
    child.stderr.on("data", write);
    child.on("error", (error) => {
      note(error.message);
      resolve(false);
    });
    child.on("close", (code) => resolve(code === 0));
  });
}

/** Proces pilnowany: po niespodziewanym końcu startuje od nowa, ale nie w kółko. */
function keep(name, args, cwd, extra = {}) {
  const failures = [];
  const start = () => {
    const child = spawn(python, args, { cwd, env: { ...env, ...extra }, windowsHide: true, stdio: ["ignore", "pipe", "pipe"] });
    children.add(child);
    child.stdout.on("data", write);
    child.stderr.on("data", write);
    child.on("error", (error) => note(`${name}: ${error.message}`));
    child.on("close", (code) => {
      children.delete(child);
      if (stopping) return;
      const now = Date.now();
      failures.push(now);
      while (failures[0] < now - 60_000) failures.shift();
      if (failures.length > 5) {
        note(`${name} kończy się zbyt często (kod ${code}), zatrzymuję XBPM. Szczegóły wyżej.`);
        stop(1);
        return;
      }
      note(`${name} zakończył działanie (kod ${code}), uruchamiam ponownie za 3 s.`);
      setTimeout(() => !stopping && start(), 3000);
    });
  };
  start();
}

function newest(path) {
  const info = statSync(path);
  if (!info.isDirectory()) return info.mtimeMs;
  return readdirSync(path).reduce((max, name) => Math.max(max, newest(join(path, name))), 0);
}

/** Po aktualizacji ze źródeł pliki UI są nowsze niż zbudowana aplikacja. */
function webStale() {
  const index = join(frontend, "dist", "index.html");
  if (!existsSync(index)) return true;
  const built = statSync(index).mtimeMs;
  return ["src", "public", "index.html", "package-lock.json"].some((p) => existsSync(join(frontend, p)) && newest(join(frontend, p)) > built);
}

process.on("SIGINT", () => stop(0));
process.on("SIGTERM", () => stop(0));
writeFileSync(PID_FILE, String(process.pid));

if (!bridgeOnly) {
  if (webStale()) {
    note("Buduję interfejs po zmianie plików...");
    if (!(await once(process.execPath, [join(frontend, "node_modules", "vite", "bin", "vite.js"), "build"], frontend))) {
      note("Budowa interfejsu nie powiodła się, zostaje poprzednia wersja.");
    }
  }
  if (!(await once(python, ["-m", "alembic", "upgrade", "head"], backend))) {
    note("Migracja bazy nie powiodła się.");
    stop(1);
  }
}
if (!stopping) {
  if (!bridgeOnly) {
    keep("API", ["-m", "uvicorn", "app.main:create_app", "--factory", "--host", config.XBPM_HOST, "--port", config.XBPM_PORT, "--proxy-headers"], backend);
  }
  if (bridgeOnly) keep("Bridge", ["-m", "abpm_bridge"], bridge);
  else if (config.XBPM_BRIDGE === "1") keep("Bridge", ["-m", "abpm_bridge"], bridge, { ABPM_BRIDGE_TARGET: `http://127.0.0.1:${config.XBPM_PORT}` });
  note(`XBPM uruchomiony (PID ${process.pid}).`);
}
