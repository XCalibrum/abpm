// SPDX-License-Identifier: LicenseRef-ABPM
import { spawn } from "node:child_process";
import { existsSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const root = dirname(dirname(fileURLToPath(import.meta.url)));
const python = process.platform === "win32"
  ? join(root, "backend", ".venv", "Scripts", "python.exe")
  : join(root, "backend", ".venv", "bin", "python");

if (!existsSync(python)) {
  console.error("Nie znaleziono środowiska backendu. Najpierw uruchom: npm run setup");
  process.exit(1);
}

const child = spawn(python, process.argv.slice(2), {
  cwd: join(root, "backend"),
  stdio: "inherit",
});

child.on("error", (error) => {
  console.error(`Nie udało się uruchomić polecenia backendu: ${error.message}`);
  process.exitCode = 1;
});

child.on("close", (code) => {
  process.exitCode = code ?? 1;
});
