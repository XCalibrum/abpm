// SPDX-License-Identifier: LicenseRef-ABPM
// Instalator XBPM: kreator w przeglądarce (domyślnie) albo w terminalu, oraz zarządzanie instalacją.
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";
import { runCli } from "./cli.mjs";
import { defaults, readEnv } from "./lib/config.mjs";
import { ensureNode, requirement, withNodeOnPath } from "./lib/node.mjs";
import * as service from "./lib/service.mjs";
import { removeShortcuts } from "./lib/shortcut.mjs";
import { MAC, WINDOWS, offlineBundle } from "./lib/system.mjs";
import { detectLang, translator } from "./lib/texts.mjs";
import { detach, runUpdate } from "./lib/update.mjs";
import { runWeb } from "./web.mjs";

const HELP = `node installer/install.mjs [opcje]

  (bez opcji)          kreator w przeglądarce, na serwerze bez pulpitu w terminalu
  --web | --cli        wybór widoku kreatora (--no-open: nie otwieraj przeglądarki)
  --yes                instalacja bez pytań (hasło administratora: zmienna XBPM_ADMIN_PASSWORD)
  --mode app|bridge    --access network|local    --port 8100    --public-url URL
  --data-dir KATALOG   --database-url postgresql://...
  --bridge             --bridge-port 8190        --bridge-url URL   --bridge-target URL
  --no-autostart       --no-shortcut (bez skrótu na pulpicie)    --lang pl|en
  --openhands | --no-openhands   doinstaluj OpenHands (paczka offline ma go zawsze)
  --update --from PLIK.zip|URL   aktualizacja z archiwum (kopia, podmiana, wycofanie przy błędzie)
                       --detach   uruchom w tle (dziennik: update.log w katalogu danych), np. z API
  --status | --start | --stop | --restart | --uninstall
`;

const flags = ["web", "cli", "no-open", "yes", "bridge", "no-autostart", "no-shortcut", "openhands", "no-openhands", "status", "start", "stop", "restart", "uninstall", "update", "detach", "help"];
const values = ["mode", "access", "port", "public-url", "data-dir", "database-url", "bridge-port", "bridge-url", "bridge-target", "lang", "from"];

async function main() {
  const { values: args } = parseArgs({
    options: Object.fromEntries([...flags.map((f) => [f, { type: "boolean" }]), ...values.map((v) => [v, { type: "string" }])]),
  });
  if (args.help) {
    console.log(HELP);
    return 0;
  }
  const lang = args.lang === "en" || args.lang === "pl" ? args.lang : detectLang();
  const t = translator(lang);
  const existing = readEnv();

  // za stary Node: doinstaluj przenośny i uruchom ten sam instalator na nim (polecenia zarządzania działają bez tego)
  if (!(args.status || args.stop || args.uninstall)) {
    const required = requirement();
    let node;
    try {
      node = await ensureNode(required, { onDownload: () => console.log(t("node.download", { min: required.min, current: process.versions.node })) });
    } catch (error) {
      if (error.code !== "node_old") throw error;
      console.error(t("node.failed", { min: error.min, current: error.current, detail: error.message }));
      return 1;
    }
    if (node !== process.execPath) {
      const argv = [fileURLToPath(import.meta.url), ...process.argv.slice(2)];
      return spawnSync(node, argv, { stdio: "inherit", env: withNodeOnPath(process.env, node), windowsHide: true }).status ?? 1;
    }
  }

  if (args.update) {
    if (!args.from) {
      console.error(t("update.usage"));
      return 1;
    }
    if (args.detach) return detach(existing);
    return runUpdate({ from: args.from, say: (key, vars) => (key.startsWith("update.error") || key === "update.failed" || key === "update.rollback_failed" ? console.error : console.log)(t(key, vars)) });
  }

  if (args.status || args.start || args.stop || args.restart || args.uninstall) {
    if (!existing.XBPM_MODE) {
      console.log(t("cli.not_installed"));
      return 1;
    }
    if (args.status) {
      const pid = service.runningPid();
      console.log(pid ? t("cli.running", { pid }) : t("cli.stopped"));
      return pid ? 0 : 3;
    }
    if (args.stop || args.restart) service.stop();
    if (args.uninstall) {
      service.stop();
      service.removeAutostart();
      removeShortcuts();
      console.log(t("cli.uninstalled"));
      return 0;
    }
    if (args.start && service.runningPid()) return 0;
    if ((args.start || args.restart) && !service.start()) return 1;
    console.log(t("cli.ok"));
    return 0;
  }

  const config = defaults(existing);
  const text = { mode: "mode", access: "access", "public-url": "publicUrl", "data-dir": "dataDir", "bridge-url": "bridgeUrl", "bridge-target": "bridgeTarget" };
  for (const [flag, field] of Object.entries(text)) if (args[flag] !== undefined) config[field] = args[flag];
  if (args.port !== undefined) config.port = Number(args.port);
  if (args["bridge-port"] !== undefined) config.bridgePort = Number(args["bridge-port"]);
  if (args["database-url"] !== undefined) Object.assign(config, { database: "postgres", databaseUrl: args["database-url"] });
  if (args.bridge) config.bridge = true;
  if (args["no-autostart"]) config.autostart = false;
  if (args["no-shortcut"]) config.shortcut = false;
  if (args.openhands) config.openhands = true;
  if (args["no-openhands"] && !offlineBundle()) config.openhands = false;
  if (args.yes) config.adminPassword = process.env.XBPM_ADMIN_PASSWORD ?? "";

  const desktop = WINDOWS || MAC ? !process.env.SSH_CONNECTION : Boolean(process.env.DISPLAY || process.env.WAYLAND_DISPLAY);
  if (!desktop) config.shortcut = false;
  const web = !args.yes && !args.cli && (args.web || desktop);
  if (web) return runWeb(config, { lang, upgrade: Boolean(existing.XBPM_MODE), open: !args["no-open"] });
  return runCli(config, { lang, yes: args.yes });
}

try {
  process.exitCode = await main();
} catch (error) {
  console.error(error.message);
  process.exitCode = 1;
}
