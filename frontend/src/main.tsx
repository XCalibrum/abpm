// SPDX-License-Identifier: LicenseRef-ABPM
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import "./index.css";
import { SentenceRouter } from "./modules/links";
import { AdvancedViewProvider, CurrentUserProvider } from "./modules/shell";
import { applyKioskHead, kioskSlug } from "./shared/kioskHead";
import { registerServiceWorker } from "./shared/pwa";
import { initTheme } from "./shared/theme";

initTheme();
const kiosk = kioskSlug(window.location.pathname);
if (kiosk) applyKioskHead(kiosk);
registerServiceWorker();

const root = document.getElementById("root");
if (!root) throw new Error("Brak elementu #root");

createRoot(root).render(
  <StrictMode>
    <CurrentUserProvider>
      <SentenceRouter>
        <AdvancedViewProvider>
          <App />
        </AdvancedViewProvider>
      </SentenceRouter>
    </CurrentUserProvider>
  </StrictMode>,
);
