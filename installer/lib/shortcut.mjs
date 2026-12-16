// SPDX-License-Identifier: LicenseRef-ABPM
// Skrót XBPM na pulpicie (i w menu aplikacji na Linuksie): otwiera aplikację w domyślnej przeglądarce.
import { chmodSync, existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, join } from "node:path";
import { MAC, ROOT, WINDOWS, capture } from "./system.mjs";

const LOGO = join(ROOT, "frontend", "public", "logo.png");
const ICON = join(ROOT, "runtime", "xbpm.ico");

/** Pulpit użytkownika (na Windows także przeniesiony do OneDrive). */
export function desktopDir(home = homedir()) {
  if (WINDOWS) {
    const r = capture("powershell", ["-NoProfile", "-NonInteractive", "-Command", "[Environment]::GetFolderPath('Desktop')"]);
    if (r.ok && r.text) return r.text.split(/\r?\n/).pop().trim();
  } else if (!MAC) {
    const r = capture("xdg-user-dir", ["DESKTOP"]);
    if (r.ok && r.text && r.text !== home) return r.text;
  }
  return join(home, "Desktop");
}

/** Ikona ICO z osadzonym obrazem PNG 256x256 (Windows Vista i nowsze czytają taki format). */
export function icoFromPng(png) {
  const header = Buffer.alloc(22);
  header.writeUInt16LE(1, 2); // typ: ikona
  header.writeUInt16LE(1, 4); // jeden obraz
  // szerokość i wysokość 0 oznaczają 256
  header.writeUInt16LE(1, 10); // płaszczyzny kolorów
  header.writeUInt16LE(32, 12); // bity na piksel
  header.writeUInt32LE(png.length, 14);
  header.writeUInt32LE(22, 18);
  return Buffer.concat([header, png]);
}

const xml = (text) => text.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");

/** Pliki skrótów dla systemu jako [{ path, content, executable }]. */
export function shortcutFiles(url, { platform = process.platform, desktop, home = homedir(), icon = ICON, logo = LOGO } = {}) {
  if (platform === "win32") {
    return [{ path: join(desktop, "XBPM.url"), content: `[InternetShortcut]\r\nURL=${url}\r\nIconFile=${icon}\r\nIconIndex=0\r\n` }];
  }
  if (platform === "darwin") {
    const plist = `<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict><key>URL</key><string>${xml(url)}</string></dict>
</plist>
`;
    return [{ path: join(desktop, "XBPM.webloc"), content: plist }];
  }
  const entry = ["[Desktop Entry]", "Type=Application", "Name=XBPM", `Exec=xdg-open ${url}`, `Icon=${logo}`, "Terminal=false", "Categories=Office;", ""].join("\n");
  return [
    { path: join(desktop, "XBPM.desktop"), content: entry, executable: true },
    { path: join(home, ".local", "share", "applications", "xbpm.desktop"), content: entry, executable: true },
  ];
}

export function installShortcuts(url) {
  if (WINDOWS) {
    mkdirSync(dirname(ICON), { recursive: true });
    writeFileSync(ICON, icoFromPng(readFileSync(LOGO)));
  }
  const files = shortcutFiles(url, { desktop: desktopDir() });
  for (const file of files) {
    mkdirSync(dirname(file.path), { recursive: true });
    writeFileSync(file.path, file.content);
    if (file.executable) {
      chmodSync(file.path, 0o755);
      // GNOME uruchamia plik z pulpitu dopiero po oznaczeniu go jako zaufany
      capture("gio", ["set", file.path, "metadata::trusted", "true"]);
    }
  }
  return files.map((f) => f.path);
}

export function removeShortcuts() {
  for (const file of shortcutFiles("", { desktop: desktopDir() })) if (existsSync(file.path)) rmSync(file.path, { force: true });
}
