// SPDX-License-Identifier: LicenseRef-ABPM
// Autostart z poziomu działającej aplikacji (Ustawienia): `node installer/autostart.mjs status|on|off`.
// Wypisuje jedną linię JSON: { enabled, kind, note }. `kind` to zainstalowany sposób (task, startup, systemd-*, launchd).
import { pathToFileURL } from "node:url";
import { readEnv, writeEnv } from "./lib/config.mjs";
import * as service from "./lib/service.mjs";

/** Stan autostartu na tym komputerze (sprawdzany w systemie, nie w xbpm.env). */
export function status(kind = service.installedKind()) {
  return { enabled: kind !== null, kind, note: null };
}

/** Włącza albo wyłącza autostart i zapamiętuje wybór w xbpm.env, żeby aktualizacja go nie cofnęła. */
export function change(on, api = service, env = { read: readEnv, write: writeEnv }) {
  let note = null;
  if (on) note = api.installAutostart().note;
  else api.removeAutostart();
  const result = { ...status(api.installedKind()), note };
  // wyłączenie, które się nie udało (np. zadanie założone przez administratora), nie może zostać zapamiętane
  const enabled = on ? result.enabled || note !== null : result.enabled;
  env.write({ ...env.read(), XBPM_AUTOSTART: enabled ? "1" : "0" });
  return result;
}

if (import.meta.url === pathToFileURL(process.argv[1]).href) {
  const action = process.argv[2];
  if (!["status", "on", "off"].includes(action)) {
    console.error("Użycie: node installer/autostart.mjs status|on|off");
    process.exit(2);
  }
  console.log(JSON.stringify(action === "status" ? status() : change(action === "on")));
}
