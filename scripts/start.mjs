// SPDX-License-Identifier: LicenseRef-ABPM
// npm run start: przy pierwszym uruchomieniu instaluje zależności (setup), potem startuje API i UI (dev).
import { spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { requireNode } from "../installer/lib/node.mjs";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
requireNode(root);
const windows = process.platform === "win32";
const python = join(root, "backend", ".venv", windows ? join("Scripts", "python.exe") : join("bin", "python"));
const ready = existsSync(python) && existsSync(join(root, "frontend", "node_modules"));

const run = (script) => spawnSync(process.execPath, [join(root, "scripts", script)], { cwd: root, stdio: "inherit" }).status ?? 1;

if (!ready) {
  console.log("Pierwsze uruchomienie: instaluję zależności.");
  const code = run("setup.mjs");
  if (code !== 0) process.exit(code);
}
process.exit(run("dev.mjs"));
