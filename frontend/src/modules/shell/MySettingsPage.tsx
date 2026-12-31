// SPDX-License-Identifier: LicenseRef-ABPM
import { useAssistantList } from "@/shared/assistantList";
import { OCTOPUS_SHORTCUT, setOctopusHidden, useOctopusHidden } from "@/shared/octopusChoice";
import { useAccess } from "./access";
import { outline } from "@/shared/outline";
import { Monitor, Moon, Settings, Sun } from "lucide-react";
import { Card, Page, Segmented, Switch } from "@/modules/design_system";
import { useT } from "@/shared/i18n";
import { ConnectedAppsCard } from "@/modules/ext_apps";
import { MyLimitsCard } from "@/modules/runs";
import { savedLocally } from "@/shared/saveStatus";
import { useTheme, type ThemeChoice } from "@/shared/theme";
import { InstallAppCard } from "./InstallAppCard";
import { LocaleSwitcher } from "./LocaleSwitcher";

/** Ustawienia aktualnego użytkownika (podwidok otwierany z menu użytkownika). Zmiany działają od razu. */
export function MySettingsPage() {
  const t = useT();
  const { choice, setChoice } = useTheme();
  const { allows } = useAccess();
  const octopusHidden = useOctopusHidden();
  useAssistantList({ params: [], outline: () => outline() });
  return (
    <Page title={t("user.my_settings")} crumbs={[{ label: t("app.name"), to: "/" }]}>
      <Card title={t("me.basics")} icon={Settings} collapseKey="me.basics">
        <div className="space-y-4">
          <div className="flex flex-col items-start gap-1">
            <span className="text-sm font-medium">{t("ui.language")}</span>
            <LocaleSwitcher inline />
          </div>
          <div className="flex flex-col items-start gap-1">
            <span className="text-sm font-medium">{t("settings.theme")}</span>
            <Segmented<ThemeChoice>
              label={t("settings.theme")}
              value={choice}
              onChange={(c) => { setChoice(c); savedLocally(); }}
              options={[
                { value: "default", label: t("theme.default") },
                { value: "light", label: t("theme.light"), icon: Sun },
                { value: "dark", label: t("theme.dark"), icon: Moon },
                { value: "system", label: t("theme.system"), icon: Monitor },
              ]}
            />
          </div>
          {allows("agent.run") && (
            <Switch
              label={t("view.octopus.show", { keys: OCTOPUS_SHORTCUT })}
              checked={!octopusHidden}
              onChange={(on) => {
                setOctopusHidden(!on);
                savedLocally();
              }}
            />
          )}
        </div>
      </Card>
      <InstallAppCard />
      <MyLimitsCard />
      <ConnectedAppsCard />
    </Page>
  );
}
