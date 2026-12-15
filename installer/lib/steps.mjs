// SPDX-License-Identifier: LicenseRef-ABPM
// Plan i przebieg instalacji. Widoki (przeglądarka, terminal) dostają tylko zdarzenia przez `emit`.
import { existsSync, mkdirSync } from "node:fs";
import { join } from "node:path";
import { envFor, publicUrlOf, readEnv, writeEnv } from "./config.mjs";
import * as service from "./service.mjs";
import { ROOT, bundleFits, claudeStatus, findPython, healthy, npm, offlineBundle, portFree, run, venvPython } from "./system.mjs";

const backend = join(ROOT, "backend");
const frontend = join(ROOT, "frontend");
const bridge = join(ROOT, "bridge");

/** Stan komputera pokazywany przed instalacją. `ok: false` z `required` blokuje instalację. */
export function checks() {
  const python = findPython();
  const claude = claudeStatus();
  const bundle = offlineBundle();
  return [
    ...(bundle ? [{ id: "bundle", ok: bundleFits(bundle, python), required: true, detail: `${bundle.version}, ${bundle.platform}/${bundle.arch}, Python ${bundle.python}` }] : []),
    { id: "node", ok: true, required: true, detail: process.versions.node },
    { id: "python", ok: Boolean(python), required: true, detail: python?.version ?? "" },
    { id: "claude", ok: claude.loggedIn, required: false, detail: claude.installed ? (claude.loggedIn ? "logged_in" : "not_logged_in") : "missing" },
  ];
}

export function plan(config) {
  if (config.mode === "bridge") return ["stop", "venv", "packages", "config", ...(config.autostart ? ["autostart"] : []), "start"];
  return [
    "stop",
    "venv",
    "packages",
    "openhands",
    "web",
    "config",
    "database",
    "admin",
    ...(config.autostart ? ["autostart"] : []),
    "start",
  ];
}

export async function install(config, emit) {
  const python = findPython();
  if (!python) throw new Error("Python 3.12+");
  const bridgeOnly = config.mode === "bridge";
  const project = bridgeOnly ? bridge : backend;
  const venv = join(project, ".venv");
  const py = venvPython(venv);
  const log = (line) => emit({ type: "log", line });
  const env = { ...process.env, ...envFor(config), PYTHONUTF8: "1" };
  const result = { url: bridgeOnly ? `http://localhost:${config.bridgePort}` : publicUrlOf(config), notes: [], admin: null };

  const createVenv = async (dir) => {
    if (!existsSync(venvPython(dir))) await run(python.command, [...python.args, "-m", "venv", dir], { log });
  };
  // z paczki offline pip nie sięga do internetu: bierze wszystko z offline/wheels (także narzędzia budowania)
  const bundle = offlineBundle();
  const offlineArgs = bundle ? ["--no-index", "--find-links", join(ROOT, "offline", "wheels")] : [];
  const pip = (interpreter, args, cwd) => run(interpreter, ["-m", "pip", "install", "--disable-pip-version-check", ...offlineArgs, ...args], { cwd, log });

  const actions = {
    stop: async () => {
      service.stop();
      for (const port of bridgeOnly ? [config.bridgePort] : [config.port, ...(config.bridge ? [config.bridgePort] : [])]) {
        let free = false;
        for (let i = 0; i < 20 && !free; i += 1) {
          free = await portFree(port, "0.0.0.0") && await portFree(port);
          if (!free) await new Promise((resolve) => setTimeout(resolve, 500));
        }
        if (!free) throw Object.assign(new Error(`port ${port}`), { code: "port_busy", port });
      }
    },
    venv: () => createVenv(venv),
    packages: () => pip(py, ["-e", "."], project),
    openhands: async () => {
      const dir = join(backend, ".venv-openhands");
      await createVenv(dir);
      await pip(venvPython(dir), ["-r", "openhands_worker/requirements.txt"], backend);
    },
    web: async () => {
      if (bundle) return; // interfejs jest już zbudowany w paczce
      await npm([existsSync(join(frontend, "package-lock.json")) ? "ci" : "install", "--no-audit", "--no-fund"], { cwd: frontend, log });
      await npm(["run", "build"], { cwd: frontend, log });
    },
    config: async () => {
      if (!bridgeOnly) mkdirSync(config.dataDir, { recursive: true });
      writeEnv(envFor(config));
    },
    database: () => run(py, ["-m", "alembic", "upgrade", "head"], { cwd: backend, env: { ...env, ...readEnv() }, log }),
    admin: async () => {
      const adminEnv = { ...env, ...readEnv(), ...(config.adminPassword ? { ABPM_ADMIN_PASSWORD: config.adminPassword } : {}) };
      const out = await run(py, ["-m", "app.first_admin"], { cwd: backend, env: adminEnv });
      const found = /^admin:(exists|set|file:(.+))$/m.exec(out);
      result.admin = found?.[2] ? { state: "file", file: found[2] } : { state: found?.[1] ?? "set" };
    },
    autostart: async () => {
      const { note } = service.installAutostart();
      if (note) result.notes.push(note);
    },
    start: async () => {
      if (!service.start()) throw new Error("service start");
      const port = bridgeOnly ? config.bridgePort : config.port;
      if (!(await healthy(`http://127.0.0.1:${port}${bridgeOnly ? "/health" : "/api/health"}`))) {
        throw Object.assign(new Error("health"), { code: "no_health" });
      }
    },
  };

  if (!config.autostart) service.removeAutostart();
  for (const id of plan(config)) {
    emit({ type: "step", id, state: "run" });
    try {
      await actions[id]();
    } catch (error) {
      emit({ type: "step", id, state: "fail" });
      throw error;
    }
    emit({ type: "step", id, state: "done" });
  }
  if (!bridgeOnly && config.bridge) result.notes.push("note.bridge_enable");
  if (!bridgeOnly && !claudeStatus().loggedIn) result.notes.push("note.claude");
  if (!bridgeOnly && config.access === "network" && !result.url.startsWith("https://")) result.notes.push("note.http");
  return result;
}
