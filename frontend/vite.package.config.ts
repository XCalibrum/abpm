// SPDX-License-Identifier: LicenseRef-ABPM
/** Paczka strony na zewnętrzny serwer: gotowy HTML, JS i CSS z adresami względnymi (działa też w podkatalogu)
 * oraz `files.json` z listą plików, z których XBPM składa ZIP (`modules/pages/packageZip.ts`). */
import { fileURLToPath, URL } from "node:url";
import react from "@vitejs/plugin-react";
import { defineConfig, type Plugin } from "vite";

function fileList(): Plugin {
  return {
    name: "xbpm-page-package-files",
    enforce: "post",
    generateBundle(_, bundle) {
      this.emitFile({ type: "asset", fileName: "files.json", source: JSON.stringify(Object.keys(bundle).sort()) });
    },
  };
}

export default defineConfig({
  base: "./",
  publicDir: false,
  plugins: [react(), fileList()],
  resolve: {
    alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) },
  },
  build: {
    outDir: "dist/page-package",
    emptyOutDir: true,
    rollupOptions: { input: fileURLToPath(new URL("./page-package.html", import.meta.url)) },
  },
});
