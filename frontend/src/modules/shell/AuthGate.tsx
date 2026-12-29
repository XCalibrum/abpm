// SPDX-License-Identifier: LicenseRef-ABPM
import type { ReactNode } from "react";
import { useLocation } from "react-router-dom";
import { ProgressIndicator } from "@/modules/design_system";
import { useCurrentUser } from "./CurrentUser";
import { ForcedPasswordPage } from "./ForcedPasswordPage";
import { LoginPage } from "./LoginPage";

/** Ścieżki dostępne bez logowania (formularz i strona publiczna, kiosk z tokenem urządzenia). */
const isPublicPath = (path: string) => path.startsWith("/public/") || path.startsWith("/kiosk/");

/**
 * Bramka autoryzacji aplikacji (ADR-001 D9): decyduje, co wyświetlić, zanim `App` nie wie o sesji.
 * - brak/`user===null` + `needsLogin` → od razu `LoginPage` (bez „mignięcia" ekranu aplikacji po wygasłej sesji);
 * - `user===null` + brak `needsLogin` → pierwsze `/me` trwa (lub jest ponawiane po błędzie sieci) → lekki ekran ładowania;
 * - w pozostałych przypadkach (sesja aktywna albo ścieżka publiczna) → właściwa aplikacja.
 *
 * Obejmuje `<App/>` (i `main.tsx`), a nie `renderApp(<Komponent/>)` w testach komponentowych —
 * te renderują komponenty poza `AuthGate`, więc zachowują synchroniczny render bez czekania na `/me`.
 */
export function AuthGate({ children }: { children: ReactNode }) {
  const { user, needsLogin } = useCurrentUser();
  const { pathname } = useLocation();
  if (!isPublicPath(pathname) && user === null) {
    if (needsLogin) return <LoginPage />;
    return <ProgressIndicator active blocking />;
  }
  if (!isPublicPath(pathname) && user?.must_change_password) return <ForcedPasswordPage />;
  return <>{children}</>;
}
