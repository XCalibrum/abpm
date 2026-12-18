// SPDX-License-Identifier: LicenseRef-ABPM
// Odpowiedzi kreatora, ich walidacja i plik xbpm.env (jedyne źródło konfiguracji zainstalowanej aplikacji).
import { chmodSync, existsSync, readFileSync, writeFileSync } from "node:fs";
import { hostname } from "node:os";
import { isAbsolute, join, resolve } from "node:path";
import { ENV_FILE, ROOT, defaultDataDir, offlineBundle, openhandsInstalled } from "./system.mjs";

const MIN_PASSWORD = 10;

// paczka offline ma OpenHands w środku i instaluje go zawsze, w pozostałych przypadkach decyduje użytkownik
const openhandsDefault = (existing) => Boolean(offlineBundle()) || (existing.XBPM_OPENHANDS ? existing.XBPM_OPENHANDS === "1" : openhandsInstalled());

export function defaults(existing = {}, { openhands = openhandsDefault(existing) } = {}) {
  const port = Number(existing.XBPM_PORT) || 8100;
  const database = existing.ABPM_DATABASE_URL ?? "";
  const postgres = database.startsWith("postgresql");
  return {
    mode: existing.XBPM_MODE === "bridge" ? "bridge" : "app",
    // nowa instalacja słucha tylko na tym komputerze, dostęp z sieci to świadomy wybór (bez https hasła idą jawnie)
    access: existing.XBPM_HOST === "0.0.0.0" ? "network" : "local",
    port,
    publicUrl: existing.XBPM_PUBLIC_URL ?? "",
    dataDir: existing.ABPM_DATA_DIR || defaultDataDir(),
    database: postgres ? "postgres" : "sqlite",
    databaseUrl: postgres ? database : "",
    adminPassword: "",
    bridge: existing.XBPM_BRIDGE === "1",
    bridgePort: Number(existing.ABPM_BRIDGE_PORT) || 8190,
    bridgeUrl: existing.ABPM_BRIDGE_PUBLIC_URL ?? "",
    bridgeTarget: existing.ABPM_BRIDGE_TARGET && existing.XBPM_MODE === "bridge" ? existing.ABPM_BRIDGE_TARGET : "",
    autostart: existing.XBPM_AUTOSTART !== "0",
    shortcut: existing.XBPM_SHORTCUT !== "0",
    openhands,
    // szybka instalacja: zajęty port nie przerywa, bierzemy następny wolny
    autoPort: false,
  };
}

export const hostOf = (config) => (config.access === "local" ? "127.0.0.1" : "0.0.0.0");

export function publicUrlOf(config, host = hostname()) {
  if (config.publicUrl) return config.publicUrl.replace(/\/+$/, "");
  return `http://${config.access === "local" ? "localhost" : host.toLowerCase()}:${config.port}`;
}

const isUrl = (text) => {
  try {
    const url = new URL(text);
    return (url.protocol === "http:" || url.protocol === "https:") && Boolean(url.host);
  } catch {
    return false;
  }
};
const validPort = (port) => Number.isInteger(port) && port > 0 && port < 65536;

/** Lista błędów jako { field, code }. Teksty kodów są w texts.mjs (`error.<code>`). */
export function validate(config, { needsPassword = true } = {}) {
  const errors = [];
  const add = (field, code) => errors.push({ field, code });
  for (const [field, value] of Object.entries(config)) {
    if (typeof value === "string" && /[\r\n\0]/.test(value)) add(field, "newline");
  }
  if (!["app", "bridge"].includes(config.mode)) add("mode", "choice");
  if (config.mode === "bridge") {
    if (!isUrl(config.bridgeTarget)) add("bridgeTarget", "url");
    if (!validPort(config.bridgePort)) add("bridgePort", "port");
    return errors;
  }
  if (!["local", "network"].includes(config.access)) add("access", "choice");
  if (!validPort(config.port)) add("port", "port");
  if (config.publicUrl && (!isUrl(config.publicUrl) || new URL(config.publicUrl).pathname !== "/")) add("publicUrl", "origin");
  if (!config.dataDir || !isAbsolute(config.dataDir)) add("dataDir", "absolute");
  if (config.database === "postgres" && !/^postgresql(\+asyncpg)?:\/\/.+@.+\/.+/.test(config.databaseUrl)) add("databaseUrl", "postgres");
  if (config.bridge) {
    if (!validPort(config.bridgePort) || config.bridgePort === config.port) add("bridgePort", "port");
    if (config.bridgeUrl && !isUrl(config.bridgeUrl)) add("bridgeUrl", "url");
  }
  const password = config.adminPassword;
  if (needsPassword && password) {
    if (password.length < MIN_PASSWORD) add("adminPassword", "short");
    else if (password.toLowerCase().includes("admin")) add("adminPassword", "username");
    else if (new Set(password).size < 5) add("adminPassword", "simple");
  }
  return errors;
}

export function databaseUrlOf(config) {
  if (config.database === "postgres") return config.databaseUrl.replace(/^postgresql:\/\//, "postgresql+asyncpg://");
  return `sqlite+aiosqlite:///${join(resolve(config.dataDir), "abpm.db").replaceAll("\\", "/")}`;
}

/** Zmienne zapisywane do xbpm.env. Hasło administratora nigdy tam nie trafia. */
export function envFor(config) {
  if (config.mode === "bridge") {
    return {
      XBPM_MODE: "bridge",
      XBPM_AUTOSTART: config.autostart ? "1" : "0",
      ABPM_BRIDGE_TARGET: config.bridgeTarget.replace(/\/+$/, ""),
      ABPM_BRIDGE_HOST: "0.0.0.0",
      ABPM_BRIDGE_PORT: String(config.bridgePort),
    };
  }
  const url = publicUrlOf(config);
  const env = {
    XBPM_MODE: "app",
    XBPM_HOST: hostOf(config),
    XBPM_PORT: String(config.port),
    XBPM_PUBLIC_URL: config.publicUrl,
    XBPM_BRIDGE: config.bridge ? "1" : "0",
    XBPM_AUTOSTART: config.autostart ? "1" : "0",
    XBPM_SHORTCUT: config.shortcut ? "1" : "0",
    XBPM_OPENHANDS: config.openhands ? "1" : "0",
    ABPM_ENV: "prod",
    ABPM_DATA_DIR: resolve(config.dataDir),
    ABPM_DATABASE_URL: databaseUrlOf(config),
    ABPM_WEB_DIR: join(ROOT, "frontend", "dist"),
    ABPM_CORS_ORIGINS: url,
    ABPM_COOKIE_SECURE: url.startsWith("https://") ? "true" : "false",
    ABPM_INTERNAL_API_URL: `http://127.0.0.1:${config.port}`,
  };
  if (config.bridge) {
    env.ABPM_BRIDGE_PORT = String(config.bridgePort);
    env.ABPM_BRIDGE_HOST = "0.0.0.0";
    env.ABPM_BRIDGE_PUBLIC_URL = (config.bridgeUrl || `http://${hostname().toLowerCase()}:${config.bridgePort}`).replace(/\/+$/, "");
  }
  return env;
}

export function parseEnv(text) {
  const env = {};
  for (const line of text.split(/\r?\n/)) {
    const found = /^\s*([A-Za-z_][A-Za-z0-9_]*)=(.*)$/.exec(line);
    if (found) env[found[1]] = found[2].trim();
  }
  return env;
}

export const readEnv = (file = ENV_FILE) => (existsSync(file) ? parseEnv(readFileSync(file, "utf8")) : {});

// klucze, którymi zarządza kreator: przy ponownej instalacji znikają, gdy przestały być potrzebne
const MANAGED = /^(XBPM_|ABPM_(ENV|DATA_DIR|DATABASE_URL|WEB_DIR|CORS_ORIGINS|COOKIE_SECURE|INTERNAL_API_URL|BRIDGE_[A-Z_]+)$)/;

/** Zapis z zachowaniem linii dopisanych ręcznie (np. ABPM_SECRET_KEY). Plik tylko dla właściciela. */
export function writeEnv(env, file = ENV_FILE) {
  const extra = existsSync(file)
    ? readFileSync(file, "utf8").split(/\r?\n/).filter((line) => {
        const key = /^\s*([A-Za-z_][A-Za-z0-9_]*)=/.exec(line)?.[1];
        return key && !(key in env) && !MANAGED.test(key);
      })
    : [];
  const lines = [
    "# Konfiguracja XBPM zapisana przez instalator. Własne zmienne ABPM_* możesz dopisać poniżej.",
    ...Object.entries(env).map(([k, v]) => `${k}=${v}`),
    ...extra,
  ];
  writeFileSync(file, `${lines.join("\n")}\n`, { mode: 0o600 });
  try {
    chmodSync(file, 0o600);
  } catch {
    /* Windows: uprawnienia dziedziczone z katalogu */
  }
}
