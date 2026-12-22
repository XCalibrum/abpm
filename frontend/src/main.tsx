// SPDX-License-Identifier: LicenseRef-ABPM
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { App } from "./App";
import "./index.css";
import { AdvancedViewProvider, CurrentUserProvider } from "./modules/shell";
import { registerServiceWorker } from "./shared/pwa";
import { initTheme } from "./shared/theme";

initTheme();
registerServiceWorker();

const root = document.getElementById("root");
if (!root) throw new Error("Brak elementu #root");

createRoot(root).render(
  <StrictMode>
    <BrowserRouter>
      <CurrentUserProvider>
        <AdvancedViewProvider>
          <App />
        </AdvancedViewProvider>
      </CurrentUserProvider>
    </BrowserRouter>
  </StrictMode>,
);
