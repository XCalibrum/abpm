// SPDX-License-Identifier: LicenseRef-ABPM
import assert from "node:assert/strict";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { delimiter, join, resolve } from "node:path";
import { test } from "node:test";
import { databaseUrlOf, defaults, envFor, parseEnv, validate, writeEnv } from "../lib/config.mjs";
import { downloadNode, ensureNode, ownNode, requirement, satisfies, systemNode, withNodeOnPath } from "../lib/node.mjs";
import { launchdPlist, systemdUnit, vbsScript } from "../lib/service.mjs";
import { icoFromPng, shortcutFiles } from "../lib/shortcut.mjs";
import { firstFreePort, plan } from "../lib/steps.mjs";
import { backup, checksumOk, replaceCode, restore, sqliteFile, writeStatus } from "../lib/update.mjs";
import { runtimePython, versionAtLeast } from "../lib/system.mjs";
import { TEXTS } from "../lib/texts.mjs";
import { createInstallerServer } from "../web.mjs";

const base = () => ({ ...defaults({}), dataDir: resolve(tmpdir(), "xbpm") });

test("domyślne ustawienia przechodzą walidację", () => {
  assert.deepEqual(validate(base()), []);
});

test("walidacja łapie błędne pola", () => {
  const bad = { ...base(), port: 0, publicUrl: "https://a.pl/xbpm", dataDir: "dane", database: "postgres", databaseUrl: "mysql://x", adminPassword: "krótkie" };
  assert.deepEqual(validate(bad).map((e) => e.field), ["port", "publicUrl", "dataDir", "databaseUrl", "adminPassword"]);
  assert.equal(validate({ ...base(), adminPassword: "SuperAdmin12345" })[0].code, "username");
  assert.equal(validate({ ...base(), publicUrl: "http://a\nABPM_ENV=dev" })[0].code, "newline");
  assert.deepEqual(validate({ ...base(), mode: "bridge" }).map((e) => e.field), ["bridgeTarget"]);
});

test("konfiguracja: HTTP w sieci wyłącza Secure, HTTPS włącza, hasło nie trafia do pliku", () => {
  assert.equal(envFor(base()).XBPM_HOST, "127.0.0.1"); // nowa instalacja domyślnie tylko lokalnie
  assert.equal(defaults({ XBPM_HOST: "0.0.0.0" }).access, "network");
  const env = envFor({ ...base(), access: "network", adminPassword: "Tajne-haslo-123" });
  assert.equal(env.XBPM_HOST, "0.0.0.0");
  assert.equal(env.ABPM_COOKIE_SECURE, "false");
  assert.ok(!JSON.stringify(env).includes("Tajne"));
  const https = envFor({ ...base(), access: "local", publicUrl: "https://xbpm.firma.lan/" });
  assert.equal(https.XBPM_HOST, "127.0.0.1");
  assert.equal(https.ABPM_COOKIE_SECURE, "true");
  assert.equal(https.ABPM_CORS_ORIGINS, "https://xbpm.firma.lan");
  assert.equal(databaseUrlOf({ database: "postgres", databaseUrl: "postgresql://a:b@h/x" }), "postgresql+asyncpg://a:b@h/x");
});

test("ponowny zapis zachowuje ręczne linie i usuwa nieaktualne", () => {
  const file = join(mkdtempSync(join(tmpdir(), "xbpm-")), "xbpm.env");
  writeEnv(envFor({ ...base(), bridge: true }), file);
  writeFileSync(file, `${readFileSync(file, "utf8")}ABPM_SECRET_KEY=moj-klucz\n`);
  writeEnv(envFor(base()), file);
  const env = parseEnv(readFileSync(file, "utf8"));
  assert.equal(env.ABPM_SECRET_KEY, "moj-klucz");
  assert.equal(env.ABPM_BRIDGE_PUBLIC_URL, undefined);
  assert.equal(defaults(env).bridge, false);
  assert.equal(defaults(env).port, 8100);
});

test("plan instalacji zależy od wyborów", () => {
  assert.ok(!plan({ ...base(), mode: "bridge" }).includes("database"));
  assert.ok(plan({ ...base(), openhands: true }).includes("openhands"));
  assert.ok(!plan({ ...base(), openhands: false }).includes("openhands"));
  assert.ok(!plan({ ...base(), mode: "bridge", openhands: true }).includes("openhands"));
  assert.equal(defaults({}, { openhands: false }).openhands, false);
  assert.equal(defaults({ XBPM_OPENHANDS: "1" }).openhands, true);
  assert.equal(envFor({ ...base(), openhands: true }).XBPM_OPENHANDS, "1");
  assert.ok(!plan({ ...base(), autostart: false }).includes("autostart"));
  assert.ok(plan(base()).includes("shortcut"));
  assert.ok(!plan({ ...base(), shortcut: false }).includes("shortcut"));
  assert.ok(!plan({ ...base(), mode: "bridge" }).includes("shortcut"));
  assert.equal(envFor({ ...base(), shortcut: false }).XBPM_SHORTCUT, "0");
  assert.equal(defaults({ XBPM_SHORTCUT: "0" }).shortcut, false);
});

test("szybka instalacja bierze pierwszy wolny port", async () => {
  const busy = new Set([8100, 8101]);
  assert.equal(await firstFreePort(8100, async (p) => !busy.has(p)), 8102);
  assert.equal(await firstFreePort(8100, async () => false), 8100);
});

test("Python pobrany do runtime/python: najnowszy katalog z interpreterem", () => {
  const root = mkdtempSync(join(tmpdir(), "xbpm-rt-"));
  assert.equal(runtimePython(root, true), null);
  for (const dir of ["cpython-3.12.9-windows-x86_64-none", "cpython-3.13.18-windows-x86_64-none", "cpython-3.14.0-pusty"]) mkdirSync(join(root, "runtime", "python", dir), { recursive: true });
  writeFileSync(join(root, "runtime", "python", "cpython-3.12.9-windows-x86_64-none", "python.exe"), "");
  writeFileSync(join(root, "runtime", "python", "cpython-3.13.18-windows-x86_64-none", "python.exe"), "");
  assert.equal(runtimePython(root, true), join(root, "runtime", "python", "cpython-3.13.18-windows-x86_64-none", "python.exe"));
  assert.equal(runtimePython(root, false), null);
});

test("skróty na pulpicie: Windows, macOS i Linux", () => {
  const url = "http://localhost:8100";
  const [win] = shortcutFiles(url, { platform: "win32", desktop: "D:\\Pulpit Ola", icon: "C:\\xbpm\\runtime\\xbpm.ico" });
  assert.equal(win.path, join("D:\\Pulpit Ola", "XBPM.url"));
  assert.match(win.content, /^\[InternetShortcut\]\r\nURL=http:\/\/localhost:8100\r\nIconFile=C:\\xbpm/);
  const [mac] = shortcutFiles("http://a/?x=1&y=2", { platform: "darwin", desktop: "/Users/ola/Desktop" });
  assert.ok(mac.path.endsWith("XBPM.webloc"));
  assert.ok(mac.content.includes("<string>http://a/?x=1&amp;y=2</string>"));
  const linux = shortcutFiles(url, { platform: "linux", desktop: "/home/ola/Pulpit", home: "/home/ola", logo: "/opt/xbpm/logo.png" });
  assert.equal(linux.length, 2);
  assert.ok(linux.every((f) => f.executable && f.content.includes("Exec=xdg-open http://localhost:8100") && f.content.includes("Icon=/opt/xbpm/logo.png")));
  const png = Buffer.from([0x89, 0x50, 0x4e, 0x47, 1, 2, 3]);
  const ico = icoFromPng(png);
  assert.deepEqual([ico.readUInt16LE(2), ico.readUInt16LE(4), ico.readUInt32LE(14), ico.readUInt32LE(18)], [1, 1, png.length, 22]);
  assert.deepEqual(ico.subarray(22), png);
});

test("pliki autostartu radzą sobie ze spacjami w ścieżkach", () => {
  const unit = { node: "/opt/node js/bin/node", serve: "/srv/x y/serve.mjs", root: "/srv/x y", path: "/usr/bin:/a&b" };
  assert.match(systemdUnit(unit), /ExecStart="\/opt\/node js\/bin\/node" "\/srv\/x y\/serve\.mjs"/);
  assert.match(systemdUnit({ ...unit, user: "jan" }), /User=jan[\s\S]*multi-user\.target/);
  assert.match(launchdPlist(unit), /<string>\/usr\/bin:\/a&amp;b<\/string>/);
  assert.match(vbsScript({ node: "C:\\n o\\node.exe", serve: "C:\\x\\serve.mjs" }), /Run """C:\\n o\\node\.exe"" ""C:\\x\\serve\.mjs""", 0/);
});

test("wersje", () => {
  assert.ok(versionAtLeast("Python 3.13.3", 3, 12));
  assert.ok(!versionAtLeast("Python 3.11.9", 3, 12));
  assert.ok(versionAtLeast("22.11.0", 20));
});

test("teksty PL i EN mają te same klucze, bez myślnika i średnika", () => {
  assert.deepEqual(Object.keys(TEXTS.pl).sort(), Object.keys(TEXTS.en).sort());
  for (const text of [...Object.values(TEXTS.pl), ...Object.values(TEXTS.en)]) assert.doesNotMatch(text, /—|; /);
});

test("kreator w przeglądarce: token, nazwa hosta, walidacja i przebieg", async () => {
  const seen = [];
  const services = {
    checks: () => [],
    install: async (config, emit) => {
      seen.push(config);
      emit({ type: "step", id: "venv", state: "done" });
      return { url: "http://x", notes: [], admin: null };
    },
  };
  const server = createInstallerServer({ defaults: base(), lang: "pl", upgrade: false, token: "sekret", services });
  await new Promise((done) => server.listen(0, "127.0.0.1", done));
  const url = `http://127.0.0.1:${server.address().port}`;
  const call = (path, body, token = "sekret") =>
    fetch(url + path, { method: body ? "POST" : "GET", headers: { "X-Installer-Token": token }, body: body && JSON.stringify(body) });
  try {
    assert.equal((await fetch(`${url}/`)).status, 200);
    assert.equal((await call("/api/state", null, "zly")).status, 401);
    assert.equal((await call("/api/install", { port: -1 })).status, 422);
    assert.equal(seen.length, 0);
    assert.equal((await call("/api/install", { port: "8123", obcePole: "x" })).status, 202);
    const progress = await (await call("/api/progress?since=0")).json();
    assert.equal(progress.result.url, "http://x");
    assert.equal(seen[0].port, 8123);
    assert.equal(seen[0].obcePole, undefined);
  } finally {
    server.close();
    server.closeAllConnections();
  }
});

test("obca nazwa hosta jest odrzucana", async () => {
  const { request } = await import("node:http");
  const server = createInstallerServer({ defaults: base(), lang: "pl", upgrade: false, token: "t" });
  await new Promise((done) => server.listen(0, "127.0.0.1", done));
  try {
    const status = await new Promise((done, fail) => {
      const req = request({ host: "127.0.0.1", port: server.address().port, path: "/", headers: { Host: "evil.example" } }, (res) => {
        res.resume();
        done(res.statusCode);
      });
      req.on("error", fail);
      req.end();
    });
    assert.equal(status, 403);
  } finally {
    server.close();
    server.closeAllConnections();
  }
});

const put = (file, text) => {
  mkdirSync(join(file, ".."), { recursive: true });
  writeFileSync(file, text);
};

test("aktualizacja: podmiana kodu usuwa stare pliki, zostawia środowiska, kopia pozwala wrócić", () => {
  const dir = mkdtempSync(join(tmpdir(), "xbpm-upd-"));
  const root = join(dir, "root");
  const next = join(dir, "next");
  const saved = join(dir, "saved");
  const dbFile = join(dir, "data", "abpm.db");
  put(join(root, "backend", "modules", "stary", "a.py"), "stary");
  put(join(root, "backend", "app", "main.py"), "v1");
  put(join(root, "backend", ".venv", "pyvenv.cfg"), "venv");
  put(join(root, "frontend", "node_modules", "x", "i.js"), "nm");
  put(join(root, "package.json"), "v1");
  put(join(root, "xbpm.env"), "XBPM_PORT=8100");
  put(join(root, ".secret"), "klucz");
  put(dbFile, "dane1");
  put(join(next, "backend", "app", "main.py"), "v2");
  put(join(next, "package.json"), "v2");
  const env = { ABPM_DATABASE_URL: `sqlite+aiosqlite:///${dbFile.replaceAll("\\", "/")}` };
  assert.equal(sqliteFile(env.ABPM_DATABASE_URL).endsWith("abpm.db"), true);
  assert.equal(sqliteFile("postgresql+asyncpg://a:b@h/x"), null);

  assert.equal(backup(root, saved, env, ["package.json"]).database, "sqlite");
  replaceCode(root, next);
  assert.equal(readFileSync(join(root, "backend", "app", "main.py"), "utf8"), "v2");
  assert.equal(readFileSync(join(root, "package.json"), "utf8"), "v2");
  assert.equal(existsSync(join(root, "backend", "modules")), false);
  assert.equal(existsSync(join(root, "backend", ".venv", "pyvenv.cfg")), true);
  assert.equal(existsSync(join(root, "frontend", "node_modules", "x", "i.js")), true);
  assert.equal(readFileSync(join(root, ".secret"), "utf8"), "klucz");

  put(dbFile, "dane2 po migracji");
  restore(root, saved, env);
  assert.equal(readFileSync(join(root, "backend", "app", "main.py"), "utf8"), "v1");
  assert.equal(readFileSync(join(root, "backend", "modules", "stary", "a.py"), "utf8"), "stary");
  assert.equal(readFileSync(join(root, "package.json"), "utf8"), "v1");
  assert.equal(readFileSync(dbFile, "utf8"), "dane1");
});

test("kopia obejmuje bazę wybraną w Ustawieniach", () => {
  const dir = mkdtempSync(join(tmpdir(), "xbpm-db-"));
  const put = (name, text) => (mkdirSync(join(dir, name, ".."), { recursive: true }), writeFileSync(join(dir, name), text));
  put("app/backend/a.py", "kod");
  put("data/abpm.db", "stara");
  put("data/nowa.db", "nowa");
  const env = { ABPM_DATA_DIR: join(dir, "data"), ABPM_DATABASE_URL: `sqlite+aiosqlite:///${join(dir, "data", "abpm.db").replaceAll("\\", "/")}` };
  put("data/database.json", JSON.stringify({ kind: "sqlite", file: join(dir, "data", "nowa.db"), sealed: {} }));
  assert.equal(backup(join(dir, "app"), join(dir, "kopia"), env).database, "sqlite");
  put("data/nowa.db", "po migracji");
  restore(join(dir, "app"), join(dir, "kopia"), env);
  assert.equal(readFileSync(join(dir, "data", "nowa.db"), "utf8"), "nowa");
  assert.equal(readFileSync(join(dir, "data", "abpm.db"), "utf8"), "stara");
  put("data/database.json", JSON.stringify({ kind: "postgresql", file: null, sealed: {} }));
  assert.equal(backup(join(dir, "app"), join(dir, "kopia2"), env).database, "external");
});

test("suma kontrolna archiwum", async () => {
  const { createHash } = await import("node:crypto");
  const file = join(mkdtempSync(join(tmpdir(), "xbpm-sum-")), "a.zip");
  writeFileSync(file, "zawartosc");
  assert.equal(checksumOk(file), null);
  writeFileSync(`${file}.sha256`, `${createHash("sha256").update("zawartosc").digest("hex")}  a.zip\n`);
  assert.equal(checksumOk(file), true);
  writeFileSync(`${file}.sha256`, "00  a.zip\n");
  assert.equal(checksumOk(file), false);
});

test("autostart: włączenie i wyłączenie zapisuje wybór w xbpm.env", async () => {
  const { change, status } = await import("../autostart.mjs");
  let kind = null;
  const api = {
    installAutostart: () => ((kind = "task"), { kind, note: null }),
    removeAutostart: () => (kind = null),
    installedKind: () => kind,
  };
  let env = { XBPM_PORT: "8100", XBPM_AUTOSTART: "0" };
  const store = { read: () => env, write: (next) => (env = next) };
  assert.deepEqual(status(null), { enabled: false, kind: null, note: null });
  assert.equal(change(true, api, store).enabled, true);
  assert.deepEqual(env, { XBPM_PORT: "8100", XBPM_AUTOSTART: "1" });
  assert.equal(change(false, api, store).enabled, false);
  assert.equal(env.XBPM_AUTOSTART, "0");
  // wyłączenie, które się nie udało (zadanie zostaje), nie zmienia zapisanego wyboru
  kind = "task";
  api.removeAutostart = () => {};
  env.XBPM_AUTOSTART = "1";
  assert.equal(change(false, api, store).enabled, true);
  assert.equal(env.XBPM_AUTOSTART, "1");
});

test("install.cmd czyści PSModulePath przed Windows PowerShell (terminal PowerShell 7 gubi Get-FileHash)", () => {
  const cmd = readFileSync(new URL("../../install.cmd", import.meta.url), "utf8");
  assert.ok(cmd.indexOf('set "PSModulePath="') > 0);
  assert.ok(cmd.indexOf('set "PSModulePath="') < cmd.indexOf("powershell -NoProfile"));
});

test("Node: wymagana wersja i wybór najnowszej kopii z runtime", () => {
  assert.ok(satisfies(process.versions.node, requirement().min));
  assert.ok(satisfies("22.1.0", "20.19") && !satisfies("20.18.0", "20.19"));
  const root = mkdtempSync(join(tmpdir(), "xbpm-node-"));
  assert.equal(ownNode(root, "20.0"), null);
  const versions = { node: "18.0.0", "node-v22.9.0": "22.9.0", "node-v22.11.0": "22.11.0" };
  for (const dir of Object.keys(versions)) put(join(root, "runtime", dir, "node.exe"), "");
  const probe = (exe) => versions[exe.split(/[\\/]/).at(-2)];
  assert.equal(ownNode(root, "20.0", { windows: true, probe }), join(root, "runtime", "node-v22.11.0", "node.exe"));
  assert.equal(ownNode(root, "24.0", { windows: true, probe }), null);
});

test("Node: za stary pobiera nowszy, a nieudane pobranie daje czytelny błąd", async () => {
  const required = { min: "22.0", download: "22" };
  const current = { exe: "/stary/node", version: "20.1.0" };
  assert.equal(await ensureNode(required, { current: { exe: "/ok/node", version: "22.1.0" } }), "/ok/node");
  let downloaded = false;
  const find = () => (downloaded ? "/nowy/node" : null);
  const download = async () => ((downloaded = true), "/nowy/node");
  const system = () => null;
  assert.equal(await ensureNode(required, { current, find, system, download }), "/nowy/node");
  assert.equal(await ensureNode(required, { current, find: () => null, system: () => "/z/path/node" }), "/z/path/node");
  const offline = async () => {
    throw new Error("brak sieci");
  };
  await assert.rejects(ensureNode(required, { current, find: () => null, system, download: offline }), { code: "node_old", min: "22.0", current: "20.1.0" });
});

test("Node: pobranie sprawdza sumę i trafia do osobnego katalogu", async () => {
  const { createHash } = await import("node:crypto");
  const root = mkdtempSync(join(tmpdir(), "xbpm-dl-"));
  const data = Buffer.from("archiwum");
  const serve = (hash) => async (url) => {
    const body = url.endsWith(".txt") ? Buffer.from(`${hash}  node-v22.11.0-linux-x64.tar.gz\n`) : data;
    return { ok: true, arrayBuffer: async () => body };
  };
  const extract = (archive, dir) => put(join(dir, "node-v22.11.0-linux-x64", "bin", "node"), "program");
  const options = { extract, platform: "linux", arch: "x64" };
  await assert.rejects(downloadNode(root, "22", { ...options, fetcher: serve("0".repeat(64)) }), /SHA-256/);
  const exe = await downloadNode(root, "22", { ...options, fetcher: serve(createHash("sha256").update(data).digest("hex")) });
  assert.equal(exe, join(root, "runtime", "node-v22.11.0", "bin", "node"));
  assert.equal(readFileSync(exe, "utf8"), "program");
});

test("Node: jego katalog na początku PATH, także gdy klucz to Path", () => {
  const exe = join("nowy", "node");
  assert.equal(withNodeOnPath({ Path: ["a", "nowy"].join(delimiter) }, exe).Path, ["nowy", "a"].join(delimiter));
  assert.equal(withNodeOnPath({}, exe).PATH, "nowy");
});

test("Node: z PATH bierze pierwszy wystarczający, a status aktualizacji zapisuje czas", () => {
  const root = mkdtempSync(join(tmpdir(), "xbpm-path-"));
  for (const dir of ["stary", "nowy"]) put(join(root, dir, "node"), "");
  const path = [join(root, "brak"), join(root, "stary"), join(root, "nowy")].join(delimiter);
  const probe = (exe) => (exe.includes("nowy") ? "22.0.0" : "18.0.0");
  assert.equal(systemNode("20.0", { path, windows: false, probe }), join(root, "nowy", "node"));
  writeStatus(root, { state: "running", step: "node" });
  writeStatus(root, { state: "failed", code: "node_old" });
  const status = JSON.parse(readFileSync(join(root, "update-status.json"), "utf8"));
  assert.equal(status.code, "node_old");
  assert.ok(Date.parse(status.at));
});
