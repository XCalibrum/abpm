// SPDX-License-Identifier: LicenseRef-ABPM
import { Lock } from "lucide-react";
import { Navigate } from "react-router-dom";
import { EmptyState, Page } from "@/modules/design_system";
import { useT } from "@/shared/i18n";
import { useAccess } from "./access";
import { NAV_GROUPS } from "./nav";

/** Widok zamiast ekranu, do którego konto nie ma uprawnień (adres wpisany ręcznie, stary odnośnik). */
export function NoAccess() {
  const t = useT();
  return (
    <Page title={t("access.denied_title")}>
      <EmptyState icon={Lock} text={t("access.denied")} />
    </Page>
  );
}

/** Start aplikacji: pierwsza pozycja menu dostępna dla konta. */
export function Home() {
  const { allows } = useAccess();
  const first = NAV_GROUPS.flatMap((g) => g.items).find((i) => allows(i.permission));
  return <Navigate to={first?.to ?? "/pages"} replace />;
}
