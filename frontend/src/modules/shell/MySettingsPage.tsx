// SPDX-License-Identifier: LicenseRef-ABPM
import { Card, PageHeader } from "@/modules/design_system";
import { useT } from "@/shared/i18n";
import { ConnectedAppsCard } from "@/modules/ext_apps";
import { MyLimitsCard } from "@/modules/runs";
import { LocaleSwitcher } from "./LocaleSwitcher";

/** Ustawienia aktualnego użytkownika (podwidok otwierany z menu użytkownika). Zmiany działają od razu. */
export function MySettingsPage() {
  const t = useT();
  return (
    <>
      <PageHeader title={t("user.my_settings")} crumbs={[{ label: t("app.name"), to: "/" }]} />
      <Card>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <span className="text-sm">{t("ui.language")}</span>
          <LocaleSwitcher inline />
        </div>
      </Card>
      <MyLimitsCard />
      <ConnectedAppsCard />
    </>
  );
}
