// SPDX-License-Identifier: LicenseRef-ABPM
// Uruchamianie w tle i autostart: Windows (zadanie albo Autostart), Linux (systemd), macOS (launchd).
import { spawn, spawnSync } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { homedir, userInfo } from "node:os";
import { join } from "node:path";
import { MAC, ROOT, WINDOWS, capture } from "./system.mjs";

const SERVE = join(ROOT, "installer", "serve.mjs");
const TASK = "XBPM";
const PLIST_ID = "pl.calibrum.xbpm";
export const PID_FILE = join(ROOT, ".xbpm.pid");

export const paths = (home = homedir(), env = process.env) => ({
  vbs: join(env.APPDATA || join(home, "AppData", "Roaming"), "Microsoft", "Windows", "Start Menu", "Programs", "Startup", "XBPM.vbs"),
  unit: join(home, ".config", "systemd", "user", "xbpm.service"),
  systemUnit: "/etc/systemd/system/xbpm.service",
  plist: join(home, "Library", "LaunchAgents", `${PLIST_ID}.plist`),
});

const xml = (text) => text.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");

export function systemdUnit({ node, serve, root, path, user = "" }) {
  const quote = (s) => `"${s.replaceAll("\\", "\\\\").replaceAll('"', '\\"').replaceAll("%", "%%")}"`;
  return [
    "[Unit]",
    "Description=XBPM",
    "After=network-online.target",
    "",
    "[Service]",
    ...(user ? [`User=${user}`] : []),
    `WorkingDirectory=${root.replaceAll("%", "%%")}`,
    `Environment=${quote(`PATH=${path}`)}`,
    `ExecStart=${quote(node)} ${quote(serve)}`,
    "Restart=on-failure",
    "RestartSec=5",
    "",
    "[Install]",
    `WantedBy=${user ? "multi-user.target" : "default.target"}`,
    "",
  ].join("\n");
}

export function launchdPlist({ node, serve, root, path }) {
  return `<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>${PLIST_ID}</string>
  <key>ProgramArguments</key><array><string>${xml(node)}</string><string>${xml(serve)}</string></array>
  <key>WorkingDirectory</key><string>${xml(root)}</string>
  <key>EnvironmentVariables</key><dict><key>PATH</key><string>${xml(path)}</string></dict>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><dict><key>SuccessfulExit</key><false/></dict>
</dict>
</plist>
`;
}

export function vbsScript({ node, serve }) {
  return `CreateObject("WScript.Shell").Run """${node}"" ""${serve}""", 0, False\r\n`;
}

const elevated = () => (WINDOWS ? capture("net", ["session"]).ok : process.getuid?.() === 0);

function powershell(script, env = {}) {
  return capture("powershell", ["-NoProfile", "-NonInteractive", "-Command", script], { env: { ...process.env, ...env } });
}

function startDetached() {
  const child = spawn(process.execPath, [SERVE], { cwd: ROOT, detached: true, stdio: "ignore", windowsHide: true });
  child.unref();
}

/** PID z pliku tylko wtedy, gdy to nadal nasz proces (numery procesów wracają do obiegu). */
export function runningPid() {
  if (!existsSync(PID_FILE)) return null;
  const pid = Number(readFileSync(PID_FILE, "utf8").trim());
  if (!Number.isInteger(pid) || pid <= 0) return null;
  const line = WINDOWS
    ? powershell(`(Get-CimInstance Win32_Process -Filter "ProcessId=${pid}").CommandLine`).text
    : capture("ps", ["-p", String(pid), "-o", "command="]).text;
  return line.includes("serve.mjs") ? pid : null;
}

/** Zainstalowany sposób autostartu albo null. */
export function installedKind() {
  const p = paths();
  if (WINDOWS) {
    if (capture("schtasks", ["/query", "/tn", TASK]).ok) return "task";
    return existsSync(p.vbs) ? "startup" : null;
  }
  if (MAC) return existsSync(p.plist) ? "launchd" : null;
  if (existsSync(p.systemUnit)) return "systemd-system";
  return existsSync(p.unit) ? "systemd-user" : null;
}

const systemctl = (kind, args) => capture("systemctl", kind === "systemd-user" ? ["--user", ...args] : args);
const launchdDomain = () => `gui/${process.getuid()}`;

export function stop() {
  const kind = installedKind();
  if (kind === "systemd-user" || kind === "systemd-system") systemctl(kind, ["stop", "xbpm"]);
  if (kind === "launchd") capture("launchctl", ["bootout", launchdDomain(), paths().plist]);
  if (kind === "task") capture("schtasks", ["/end", "/tn", TASK]);
  const pid = runningPid();
  if (pid) {
    if (WINDOWS) spawnSync("taskkill", ["/pid", String(pid), "/T", "/F"], { stdio: "ignore" });
    else process.kill(pid, "SIGTERM");
  }
  rmSync(PID_FILE, { force: true });
}

export function start() {
  const kind = installedKind();
  if (kind === "systemd-user" || kind === "systemd-system") return systemctl(kind, ["start", "xbpm"]).ok;
  if (kind === "launchd") return capture("launchctl", ["bootstrap", launchdDomain(), paths().plist]).ok;
  if (kind === "task") return capture("schtasks", ["/run", "/tn", TASK]).ok;
  startDetached();
  return true;
}

export function removeAutostart() {
  const p = paths();
  const kind = installedKind();
  if (kind === "task") capture("schtasks", ["/delete", "/tn", TASK, "/f"]);
  if (kind === "startup") rmSync(p.vbs, { force: true });
  if (kind === "launchd") rmSync(p.plist, { force: true });
  if (kind === "systemd-user" || kind === "systemd-system") {
    systemctl(kind, ["disable", "xbpm"]);
    rmSync(kind === "systemd-user" ? p.unit : p.systemUnit, { force: true });
    systemctl(kind, ["daemon-reload"]);
  }
}

/** Ustawia autostart. Zwraca { kind, note } (note to kod komunikatu z texts.mjs albo null). */
export function installAutostart() {
  removeAutostart();
  const p = paths();
  const unit = { node: process.execPath, serve: SERVE, root: ROOT, path: process.env.PATH ?? "" };
  if (WINDOWS) {
    if (elevated()) {
      // S4U: start razem z komputerem na koncie instalującego, bez zapisywania jego hasła
      const r = powershell(
        "$a = New-ScheduledTaskAction -Execute $env:XBPM_NODE -Argument ('\"' + $env:XBPM_SERVE + '\"') -WorkingDirectory $env:XBPM_ROOT;" +
          "$p = New-ScheduledTaskPrincipal -UserId ($env:USERDOMAIN + '\\' + $env:USERNAME) -LogonType S4U;" +
          "$s = New-ScheduledTaskSettingsSet -ExecutionTimeLimit 0 -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries;" +
          `Register-ScheduledTask -TaskName ${TASK} -Action $a -Trigger (New-ScheduledTaskTrigger -AtStartup) -Principal $p -Settings $s -Force -ErrorAction Stop | Out-Null`,
        { XBPM_NODE: unit.node, XBPM_SERVE: unit.serve, XBPM_ROOT: unit.root },
      );
      if (r.ok) return { kind: "task", note: null };
    }
    mkdirSync(join(p.vbs, ".."), { recursive: true });
    // UTF-16 ze znacznikiem BOM: wscript poprawnie czyta ścieżki z polskimi znakami
    writeFileSync(p.vbs, Buffer.from(`﻿${vbsScript(unit)}`, "utf16le"));
    return { kind: "startup", note: "note.windows_logon" };
  }
  if (MAC) {
    mkdirSync(join(p.plist, ".."), { recursive: true });
    writeFileSync(p.plist, launchdPlist(unit));
    return { kind: "launchd", note: "note.mac_logon" };
  }
  if (elevated()) {
    writeFileSync(p.systemUnit, systemdUnit({ ...unit, user: process.env.SUDO_USER || userInfo().username }));
    systemctl("systemd-system", ["daemon-reload"]);
    if (systemctl("systemd-system", ["enable", "xbpm"]).ok) return { kind: "systemd-system", note: null };
    rmSync(p.systemUnit, { force: true });
    return { kind: null, note: "note.no_systemd" };
  }
  mkdirSync(join(p.unit, ".."), { recursive: true });
  writeFileSync(p.unit, systemdUnit(unit));
  systemctl("systemd-user", ["daemon-reload"]);
  if (!systemctl("systemd-user", ["enable", "xbpm"]).ok) {
    rmSync(p.unit, { force: true });
    return { kind: null, note: "note.no_systemd" };
  }
  const linger = capture("loginctl", ["enable-linger", userInfo().username]).ok;
  return { kind: "systemd-user", note: linger ? null : "note.linger" };
}
