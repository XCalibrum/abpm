// SPDX-License-Identifier: LicenseRef-ABPM
import { spawn } from "node:child_process";
import { existsSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { requireNode } from "../installer/lib/node.mjs";
import { dirname, join } from "node:path";

const root = dirname(dirname(fileURLToPath(import.meta.url)));
requireNode(root);
const backend = join(root, "backend");
const frontend = join(root, "frontend");
const python = process.platform === "win32"
  ? join(backend, ".venv", "Scripts", "python.exe")
  : join(backend, ".venv", "bin", "python");

function run(command, args, cwd, { shell = false } = {}) {
  return new Promise((resolve, reject) => {
    const child = spawn(command, args, { cwd, stdio: "inherit", shell });
    child.on("error", reject);
    child.on("close", (code) => {
      if (code === 0) resolve();
      else reject(new Error(`${command} zakończył działanie z kodem ${code ?? "nieznanym"}`));
    });
  });
}

try {
  if (!existsSync(python)) {
    console.log("Tworzę środowisko Pythona...");
    if (process.platform === "win32") {
      await run("py", ["-3", "-m", "venv", ".venv"], backend);
    } else {
      await run("python3", ["-m", "venv", ".venv"], backend);
    }
  }

  console.log("Instaluję zależności backendu...");
  await run(python, ["-m", "pip", "install", "--disable-pip-version-check", "-e", ".[dev]"], backend);

  console.log("Instaluję zależności frontendu...");
  const lock = existsSync(join(frontend, "package-lock.json"));
  await run("npm", [lock ? "ci" : "install"], frontend, { shell: process.platform === "win32" });

  console.log("Migruję bazę danych...");
  await run(python, ["-m", "alembic", "upgrade", "head"], backend);

  console.log("Gotowe. Uruchom aplikację poleceniem: npm run dev");
} catch (error) {
  console.error(`Konfiguracja nie powiodła się: ${error.message}`);
  process.exitCode = 1;
}
