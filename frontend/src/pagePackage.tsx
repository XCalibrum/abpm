// SPDX-License-Identifier: LicenseRef-ABPM
/** Wejście paczki strony na zewnętrzny serwer. Adres XBPM (albo mostu) i token linku są w `config.js`. */
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { HashRouter, Route, Routes } from "react-router-dom";
import "./index.css";
import { PackagePage } from "./modules/pages/PackagePage";
import type { PackageConfig } from "./modules/pages/packageZip";
import { setApiRoot } from "./shared/api";
import { initTheme } from "./shared/theme";

declare global {
  interface Window {
    XBPM_PAGE?: PackageConfig;
  }
}

initTheme();
const config = window.XBPM_PAGE ?? { address: "", token: "", name: "" };
setApiRoot(`${config.address}/api`);

const root = document.getElementById("root");
if (root)
  createRoot(root).render(
    <StrictMode>
      <HashRouter>
        <Routes>
          <Route path="/" element={<PackagePage token={config.token} />} />
          <Route path="/:pageId" element={<PackagePage token={config.token} />} />
        </Routes>
      </HashRouter>
    </StrictMode>,
  );
