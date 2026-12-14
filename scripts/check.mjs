// SPDX-License-Identifier: LicenseRef-ABPM
// Testy i lint całego repo bez make (Windows bez Git Bash): npm test / npm run lint
import { spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const root = dirname(dirname(fileURLToPath(import.meta.url)));
const backend = join(root, "backend");
const frontend = join(root, "frontend");
const bridge = join(root, "bridge");
const python = process.platform === "win32"
  ? join(backend, ".venv", "Scripts", "python.exe")
  : join(backend, ".venv", "bin", "python");
const mode = process.argv[2];

if (!existsSync(python)) {
  console.error("Nie znaleziono środowiska backendu. Najpierw uruchom: npm run setup");
  process.exit(1);
}

const steps = mode === "lint"
  ? [
      [python, ["-m", "ruff", "check", "."], backend],
      [python, ["-m", "ruff", "format", "--check", "."], backend],
      [python, ["-m", "mypy", "app", "modules"], backend],
      [python, ["-m", "ruff", "check", "."], bridge],
      [python, ["-m", "ruff", "format", "--check", "."], bridge],
      [python, ["-m", "mypy", "abpm_bridge"], bridge],
      [process.execPath, ["scripts/check-headers.mjs"], root],
      [process.execPath, ["scripts/version.mjs", "check"], root],
      [python, ["scripts/licenses.py", "--check"], root],
      ["npm", ["run", "lint"], frontend],
      ["npm", ["run", "typecheck"], frontend],
    ]
  : [
      [python, ["-m", "pytest"], backend],
      [python, ["-m", "pytest"], bridge],
      [process.execPath, ["--test", "scripts/cluster.test.mjs", "scripts/proxy.test.mjs", "installer/tests/installer.test.mjs"], root],
      ["npm", ["test"], frontend],
    ];

for (const [cmd, args, cwd] of steps) {
  console.log(`\n> ${[cmd === python ? "python" : cmd, ...args].join(" ")}  (${cwd === backend ? "backend" : cwd === bridge ? "bridge" : cwd === root ? "scripts" : "frontend"})`);
  const r = spawnSync(cmd, args, { cwd, stdio: "inherit", shell: cmd === "npm" && process.platform === "win32" });
  if (r.status !== 0) {
    process.exitCode = r.status || 1;
    break;
  }
}
