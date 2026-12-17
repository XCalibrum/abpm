// SPDX-License-Identifier: LicenseRef-ABPM
// Środowisko komputera: ścieżki, wykrywanie narzędzi, uruchamianie poleceń.
import { spawn, spawnSync } from "node:child_process";
import { existsSync, readFileSync, readdirSync } from "node:fs";
import net from "node:net";
import { homedir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

export const ROOT = dirname(dirname(dirname(fileURLToPath(import.meta.url))));
export const WINDOWS = process.platform === "win32";
export const MAC = process.platform === "darwin";
export const ENV_FILE = join(ROOT, "xbpm.env");

/** Paczka offline (offline/manifest.json z `npm run pack`): gotowy interfejs i koła Pythona, bez internetu. */
export function offlineBundle(root = ROOT) {
  try {
    return JSON.parse(readFileSync(join(root, "offline", "manifest.json"), "utf8"));
  } catch {
    return null;
  }
}

/** Zwykła paczka z wydania: interfejs już zbudowany, biblioteki pobierane z internetu. Znacznik leży w dist,
 * więc znika po ponownej budowie interfejsu. */
export const prebuiltWeb = (root = ROOT) => existsSync(join(root, "frontend", "dist", "prebuilt.json"));

/** Czy OpenHands jest już zainstalowany (wtedy kolejna instalacja go nie porzuca). */
export const openhandsInstalled = (root = ROOT) => existsSync(venvPython(join(root, "backend", ".venv-openhands")));

/** Czy paczka offline pasuje do tego komputera (system, architektura, Python major.minor). */
export const bundleFits = (bundle, python) =>
  bundle.platform === process.platform && bundle.arch === process.arch && Boolean(python) && python.version.split(".").slice(0, 2).join(".") === bundle.python;

export const venvPython = (venv) => join(venv, WINDOWS ? join("Scripts", "python.exe") : join("bin", "python"));

/** Domyślny katalog danych. Gdy w kopii aplikacji są już dane (praca przez `npm run dev`), zostajemy przy nich. */
export function defaultDataDir(root = ROOT, platform = process.platform, env = process.env, home = homedir()) {
  const existing = join(root, "backend", "var");
  if (existsSync(join(existing, "abpm.db"))) return existing;
  if (platform === "win32") return join(env.LOCALAPPDATA || join(home, "AppData", "Local"), "XBPM");
  if (platform === "darwin") return join(home, "Library", "Application Support", "XBPM");
  return join(env.XDG_DATA_HOME || join(home, ".local", "share"), "xbpm");
}

export function capture(command, args, options = {}) {
  const r = spawnSync(command, args, { encoding: "utf8", timeout: 30_000, ...options });
  return { ok: r.status === 0, text: `${r.stdout ?? ""}${r.stderr ?? ""}`.trim() };
}

/** Polecenie z wyjściem przekazywanym linia po linii do `log`. */
export function run(command, args, { cwd = ROOT, env, log = () => {}, shell = false } = {}) {
  return new Promise((resolve, reject) => {
    const child = spawn(command, args, { cwd, env: env ?? process.env, shell, windowsHide: true, stdio: ["ignore", "pipe", "pipe"] });
    const tail = [];
    const output = [];
    const read = (stream) => {
      let rest = "";
      stream.setEncoding("utf8");
      stream.on("data", (chunk) => {
        const lines = (rest + chunk).split(/\r?\n/);
        rest = lines.pop();
        for (const line of lines.filter(Boolean)) {
          tail.push(line);
          if (tail.length > 15) tail.shift();
          output.push(line);
          log(line);
        }
      });
      stream.on("end", () => {
        if (!rest) return;
        tail.push(rest);
        output.push(rest);
        log(rest);
      });
    };
    read(child.stdout);
    read(child.stderr);
    child.on("error", reject);
    child.on("close", (code) => {
      if (code === 0) resolve(output.join("\n"));
      else reject(new Error(`${command} ${args.join(" ")} (${code})\n${tail.join("\n")}`));
    });
  });
}

/** npm to na Windows plik .cmd, więc idzie przez powłokę (argumenty są stałe). */
export const npm = (args, options) => (WINDOWS ? run(`npm ${args.join(" ")}`, [], { ...options, shell: true }) : run("npm", args, options));

export function versionAtLeast(text, major, minor = 0) {
  const found = /(\d+)\.(\d+)/.exec(text ?? "");
  if (!found) return false;
  const [a, b] = [Number(found[1]), Number(found[2])];
  return a > major || (a === major && b >= minor);
}

/** Python pobrany przez install.cmd/install.sh do runtime/python (najnowszy katalog wygrywa) albo null. */
export function runtimePython(root = ROOT, windows = WINDOWS) {
  const dir = join(root, "runtime", "python");
  let entries = [];
  try {
    entries = readdirSync(dir).sort().reverse();
  } catch {
    return null;
  }
  for (const entry of entries) {
    const exe = windows ? join(dir, entry, "python.exe") : join(dir, entry, "bin", "python3");
    if (existsSync(exe)) return exe;
  }
  return null;
}

/** Python 3.12+: pierwszy działający kandydat jako { command, args, version } albo null. */
export function findPython() {
  const own = [process.env.XBPM_PYTHON, runtimePython()].filter(Boolean).map((p) => [p, []]);
  const candidates = WINDOWS
    ? [...own, ["py", ["-3"]], ["python", []], ["python3", []]]
    : [...own, ["python3.14", []], ["python3.13", []], ["python3.12", []], ["python3", []], ["python", []]];
  for (const [command, args] of candidates) {
    const r = capture(command, [...args, "--version"]);
    if (r.ok && versionAtLeast(r.text, 3, 12)) return { command, args, version: r.text.replace("Python ", "") };
  }
  return null;
}

export function claudeStatus() {
  const home = homedir();
  const names = WINDOWS ? ["claude.exe", "claude.cmd"] : ["claude"];
  const places = [join(home, ".local", "bin"), join(home, ".claude", "local")].flatMap((d) => names.map((n) => join(d, n)));
  const command = ["claude", ...places.filter((p) => existsSync(p))].find((c) => capture(c, ["--version"], { shell: WINDOWS && !c.endsWith(".exe") }).ok);
  if (!command) return { installed: false, loggedIn: false };
  const status = capture(command, ["auth", "status"], { shell: WINDOWS && !command.endsWith(".exe") });
  return { installed: true, loggedIn: status.ok && !/"loggedIn"\s*:\s*false/.test(status.text) };
}

export function portFree(port, host = "127.0.0.1") {
  return new Promise((resolve) => {
    const server = net.createServer();
    server.once("error", () => resolve(false));
    server.listen(port, host, () => server.close(() => resolve(true)));
  });
}

export async function healthy(url, attempts = 90) {
  for (let i = 0; i < attempts; i += 1) {
    try {
      const res = await fetch(url, { signal: AbortSignal.timeout(2000) });
      if (res.ok) return true;
    } catch {
      /* jeszcze nie wstał */
    }
    await new Promise((resolve) => setTimeout(resolve, 1000));
  }
  return false;
}

export function openBrowser(url) {
  const [command, args] = WINDOWS ? ["rundll32", ["url.dll,FileProtocolHandler", url]] : MAC ? ["open", [url]] : ["xdg-open", [url]];
  const child = spawn(command, args, { stdio: "ignore", detached: true });
  child.on("error", () => {});
  child.unref();
}
