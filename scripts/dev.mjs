// SPDX-License-Identifier: LicenseRef-ABPM
import { spawn, spawnSync } from "node:child_process";
import { appendFileSync, existsSync, readdirSync, readFileSync, statSync, watch } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import { randomBytes } from "node:crypto";
import { Cluster } from "./cluster.mjs";
import { createProxy } from "./proxy.mjs";

const root = dirname(dirname(fileURLToPath(import.meta.url)));
const target = process.argv[2] ?? "all";
const backend = join(root, "backend");
const frontend = join(root, "frontend");
const python = process.platform === "win32"
  ? join(backend, ".venv", "Scripts", "python.exe")
  : join(backend, ".venv", "bin", "python");
const vite = join(frontend, "node_modules", "vite", "bin", "vite.js");
// własne porty, by XBPM działał obok xbpm (8000/5173)
const apiPort = process.env.ABPM_API_PORT ?? "8100";
const webPort = process.env.ABPM_WEB_PORT ?? "5180";
// most dla wyzwalaczy z zewnątrz (bridge/), lokalnie obok API
const bridge = join(root, "bridge");
const bridgePort = process.env.ABPM_BRIDGE_PORT ?? "8190";

if (!["all", "api", "web"].includes(target)) {
  console.error("Użycie: npm run dev [-- api|web]");
  process.exit(1);
}

if ((target === "all" || target === "api") && !existsSync(python)) {
  console.error("Nie znaleziono środowiska backendu. Najpierw uruchom: npm run setup");
  process.exit(1);
}

if ((target === "all" || target === "web") && !existsSync(vite)) {
  console.error("Nie znaleziono zależności frontendu. Najpierw uruchom: npm run setup");
  process.exit(1);
}

const startedAt = Date.now();
const children = new Set();
let stopping = false;
let closeProxy = null;

function kill(child, signal = "SIGTERM") {
  // Windows: zamykamy całe drzewo procesów (inaczej zostają procesy potomne z otwartym portem)
  if (process.platform === "win32" && child.pid) spawnSync("taskkill", ["/pid", String(child.pid), "/T", "/F"], { stdio: "ignore" });
  else child.kill(signal);
}

function stop(signal) {
  if (stopping) return;
  stopping = true;
  for (const child of children) kill(child, signal);
  void closeProxy?.();
  setTimeout(() => process.exit(process.exitCode ?? 0), 1500).unref();
}

function start(command, args, cwd, name, env = {}, { restartable = false } = {}) {
  const child = spawn(command, args, { cwd, stdio: "inherit", env: { ...process.env, ...env } });
  children.add(child);
  child.on("error", (error) => {
    console.error(`${name}: ${error.message}`);
    process.exitCode = 1;
    stop("SIGTERM");
  });
  child.on("exit", (code) => {
    children.delete(child);
    if (stopping || child.restarting) return;
    if (restartable) {
      // błąd w kodzie API (np. składnia) — czekamy na poprawkę pliku zamiast kończyć całość
      console.error(`${name} zakończył działanie (kod ${code ?? "nieznany"}). Czekam na zmiany w plikach…`);
      return;
    }
    console.error(`${name} zakończył działanie${code === 0 ? "." : ` (kod ${code ?? "nieznany"}).`}`);
    process.exitCode = code || 1;
    stop("SIGTERM");
  });
  return child;
}

// Zdarzenia klastra trafiają też do backend/var/dev.log: konsola, z której uruchomiono npm run dev, mogła zniknąć
// (np. powłoka sesji agenta), a wtedy jedynym śladem nieudanej wymiany węzła jest ten plik.
const devLog = join(backend, "var", "dev.log");
function note(message, { error = false } = {}) {
  (error ? console.error : console.log)(message);
  try {
    appendFileSync(devLog, `${new Date().toISOString()} ${message}\n`);
  } catch {
    /* brak katalogu var przed pierwszą migracją */
  }
}

// 0xC0000142 (STATUS_DLL_INIT_FAILED): Windows nie inicjuje nowego procesu, bo konsola rodzica już nie istnieje.
// Zdarza się, gdy npm run dev uruchomiła powłoka, która się zakończyła. Pomaga tylko ponowne uruchomienie z terminala.
const DLL_INIT_FAILED = 3221225794;
const SPAWN_BROKEN = "Ten proces npm run dev nie może uruchamiać nowych procesów (kod 0xC0000142, konsola, z której go uruchomiono, już nie istnieje). API działa na starym kodzie. Zatrzymaj npm run dev i uruchom go ponownie z własnego terminala.";

// Kod backendu musi się kompilować (składnia, UTF-8), zanim ubijemy działające API — jeden błędny zapis
// (np. agent modyfikujący aplikację) nie może położyć serwera.
function compileProblem() {
  const r = spawnSync(python, ["-m", "compileall", "-q", "app", "modules", "alembic"], { cwd: backend, encoding: "utf8" });
  if (r.status === DLL_INIT_FAILED || r.error) return { spawn: true, text: r.error ? `${SPAWN_BROKEN} (${r.error.message})` : SPAWN_BROKEN };
  return r.status === 0 ? null : { spawn: false, text: `${r.stdout ?? ""}${r.stderr ?? ""}`.trim() || `kompilacja zakończona kodem ${r.status}` };
}

function migrate() {
  return spawnSync(python, ["-m", "alembic", "upgrade", "head"], { cwd: backend, stdio: "inherit" }).status === 0;
}

if (target === "all" || target === "api") {
  // jedna ścieżka schematu bazy: migracje także w dev (bez create_all)
  if (!migrate()) {
    console.error("Migracja bazy nie powiodła się.");
    process.exit(1);
  }
  // Dwa węzły API (a/b) za jednym adresem publicznym (`ABPM_API_PORT`): wymiana kodu nie przerywa pracy agentów
  // ani dostępu do API (szczegóły: scripts/cluster.mjs). Porty wewnętrzne: `ABPM_API_NODE_PORTS` (domyślnie +10, +11).
  const nodePorts = (process.env.ABPM_API_NODE_PORTS ?? `${Number(apiPort) + 10},${Number(apiPort) + 11}`).split(",").map(Number);
  const nodeToken = randomBytes(24).toString("hex");
  // adres mostu pokazywany w XBPM, gdy nikt nie ustawił własnego (środowisko albo backend/.env)
  const envFile = join(backend, ".env");
  const ownBridgeUrl = process.env.ABPM_BRIDGE_PUBLIC_URL !== undefined || (existsSync(envFile) && readFileSync(envFile, "utf8").includes("ABPM_BRIDGE_PUBLIC_URL"));
  const bridgeEnv = ownBridgeUrl ? {} : { ABPM_BRIDGE_PUBLIC_URL: `http://localhost:${bridgePort}` };
  const control = async (port, action) => {
    try {
      const res = await fetch(`http://127.0.0.1:${port}/api/internal/${action}`, { method: "POST", headers: { "X-Node-Token": nodeToken }, signal: AbortSignal.timeout(120_000) });
      return res.ok;
    } catch {
      return false;
    }
  };
  const health = async (port) => {
    try {
      const res = await fetch(`http://127.0.0.1:${port}/api/health`, { headers: { "X-Node-Token": nodeToken }, signal: AbortSignal.timeout(2000) });
      return { ok: res.ok, ...(await res.json()) };
    } catch {
      return null;
    }
  };
  const spawnNode = (name, port, role) => {
    // logowanie włącza obecność .secret/logowanie.md (konta deweloperskie, poza gitem)
    const authEnv = existsSync(join(root, ".secret", "logowanie.md")) ? { ABPM_AUTH_ENABLED: "true" } : {};
    const env = { ...process.env, ...bridgeEnv, ...authEnv, ABPM_NODE_ROLE: role, ABPM_NODE_TOKEN: nodeToken, ABPM_INTERNAL_API_URL: `http://127.0.0.1:${port}` };
    const child = spawn(python, ["-m", "uvicorn", "app.main:create_app", "--factory", "--host", "127.0.0.1", "--port", String(port)], { cwd: backend, stdio: "inherit", env });
    children.add(child);
    const exited = new Promise((resolve) => {
      child.on("exit", (code) => {
        children.delete(child);
        if (code === DLL_INIT_FAILED) note(`${name}: ${SPAWN_BROKEN}`, { error: true });
        resolve(code);
      });
      child.on("error", (error) => {
        console.error(`${name}: ${error.message}`);
        resolve(null);
      });
    });
    return { kill: () => kill(child), exited };
  };
  const proxy = createProxy({ getTarget: () => cluster.target() });
  const cluster = new Cluster({
    spawnNode,
    health,
    control,
    ports: nodePorts,
    inflight: proxy.inflight,
    sleep: (ms) => new Promise((resolve) => setTimeout(resolve, ms)),
    log: (message) => note(message),
  });
  closeProxy = proxy.close;
  await proxy.listen(Number(apiPort));
  console.log(`Uruchamiam API: http://localhost:${apiPort} (węzły ${nodePorts.join(", ")})`);
  if (!(await cluster.start())) console.error("API nie wystartowało — popraw kod backendu, a przeładuje się samo.");

  let timer = null;
  let migrationsChanged = false;
  const reload = async () => {
    timer = null;
    const problem = compileProblem();
    if (problem?.spawn) {
      note(`Zmiana w kodzie backendu NIE została wczytana. ${problem.text}`, { error: true });
      return;
    }
    if (problem) {
      // działający węzeł zostaje nietknięty; następna poprawka pliku ponowi próbę
      note(`
Zmiana w kodzie backendu NIE została wczytana — błąd w kodzie:
${problem.text}
Popraw plik, a API przeładuje się samo.
`, { error: true });
      return;
    }
    if (migrationsChanged && !migrate()) {
      console.error("Migracja bazy nie powiodła się — popraw migrację.");
      return;
    }
    migrationsChanged = false;
    note("Zmiana w kodzie backendu — uruchamiam nowy węzeł API…");
    if (!(await cluster.rollout())) {
      if (cluster.busy) {
        // trwa poprzednia wymiana — powtórz, gdy się skończy
        timer = setTimeout(() => void reload(), 3000);
      }
      return;
    }
    note("Nowy węzeł API przejął ruch.");
  };
  // Windows zgłasza zdarzenia także przy samym odczycie pliku (import modułów) — restart tylko,
  // gdy zmienił się czas modyfikacji względem migawki
  const mtimes = new Map();
  const stamp = (path) => {
    try {
      return statSync(path).mtimeMs;
    } catch {
      return -1; // plik usunięty
    }
  };
  const snapshot = (dir) => {
    for (const entry of readdirSync(dir, { withFileTypes: true })) {
      const path = join(dir, entry.name);
      if (entry.isDirectory() && entry.name !== "__pycache__") snapshot(path);
      else if (entry.name.endsWith(".py")) mtimes.set(path, stamp(path));
    }
  };
  for (const dir of ["app", "modules", "alembic"]) {
    snapshot(join(backend, dir));
    watch(join(backend, dir), { recursive: true }, (_event, file) => {
      if (!file || !String(file).endsWith(".py") || String(file).includes("__pycache__")) return;
      const path = join(backend, dir, String(file));
      const now = stamp(path);
      if (mtimes.get(path) === now) return;
      mtimes.set(path, now);
      if (dir === "alembic") migrationsChanged = true;
      if (timer) clearTimeout(timer);
      timer = setTimeout(() => void reload(), 300);
    });
  }
}

if (target === "all" || target === "api") {
  // most nie trzyma stanu ani długich połączeń, więc po zmianie kodu po prostu startuje od nowa
  const run = () => start(python, ["-m", "abpm_bridge"], bridge, "Bridge", { ABPM_BRIDGE_TARGET: `http://127.0.0.1:${apiPort}`, ABPM_BRIDGE_PORT: bridgePort }, { restartable: true });
  console.log(`Uruchamiam bridge (wyzwalacze z zewnątrz): http://localhost:${bridgePort}`);
  let child = run();
  let timer = null;
  const changed = new Map();
  watch(join(bridge, "abpm_bridge"), { recursive: true }, (_event, file) => {
    if (!file || !String(file).endsWith(".py") || String(file).includes("__pycache__")) return;
    // Windows zgłasza zdarzenia także przy samym odczycie, liczy się czas modyfikacji
    let now = -1;
    try {
      now = statSync(join(bridge, "abpm_bridge", String(file))).mtimeMs;
    } catch {
      /* plik usunięty */
    }
    if (changed.get(file) === now || (now >= 0 && now < startedAt)) return;
    changed.set(file, now);
    if (timer) clearTimeout(timer);
    timer = setTimeout(() => {
      if (stopping) return;
      note("Zmiana w kodzie bridge, uruchamiam go ponownie…");
      if (child.exitCode !== null || child.signalCode !== null) {
        child = run();
        return;
      }
      child.restarting = true;
      child.once("exit", () => {
        if (!stopping) child = run();
      });
      kill(child);
    }, 300);
  });
}

if (target === "all" || target === "web") {
  console.log(`Uruchamiam frontend: http://localhost:${webPort}`);
  start(process.execPath, [vite], frontend, "Frontend", { ABPM_API_PORT: apiPort, ABPM_WEB_PORT: webPort });
}

process.on("SIGINT", () => {
  process.exitCode = 130;
  stop("SIGINT");
});
process.on("SIGTERM", () => {
  process.exitCode = 143;
  stop("SIGTERM");
});
