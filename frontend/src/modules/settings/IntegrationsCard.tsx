// SPDX-License-Identifier: LicenseRef-ABPM
import { Mail, MonitorSmartphone, Puzzle } from "lucide-react";
import { Card, Switch } from "@/modules/design_system";
import { useT } from "@/shared/i18n";
import { KEYS, type SettingItem } from "./api";

/** Każda integracja jako osobna karta z jednym przełącznikiem; nazwa karty to nazwa kanału procesu z i18n. */
const KINDS: { kind: "desktop" | "mail" | "salesforce"; icon: typeof Puzzle }[] = [
  { kind: "desktop", icon: MonitorSmartphone },
  { kind: "mail", icon: Mail },
  { kind: "salesforce", icon: Puzzle },
];
const KEY_OF: Record<(typeof KINDS)[number]["kind"], string> = {
  desktop: KEYS.extChannelsDesktop,
  mail: KEYS.extChannelsMail,
  salesforce: KEYS.extChannelsSalesforce,
};

/**
 * Zakładka „Integracje”: trzy oddzielne karty — pulpit, poczta, Salesforce — każda z jednym przełącznikiem i jednym
 * zdaniem o tym, co daje. Wyłączona integracja chowa kanał w edytorze procesu i wycina procesy tego kanału z API aplikacji.
 */
export function IntegrationsCard({ items, errors, save }: { items: Record<string, SettingItem>; errors: Record<string, string | null>; save: (key: string, value: unknown) => Promise<boolean> }) {
  const t = useT();
  return (
    <div className="grid gap-4 lg:grid-cols-3">
      {KINDS.map(({ kind, icon: Icon }) => {
        const key = KEY_OF[kind];
        const name = t(`process.channels.kind.${kind}`);
        return (
          <Card key={kind} title={name} icon={Icon} info={t("settings.integrations.info")} collapseKey={`settings-integration-${kind}`}>
            <Switch checked={items[key]?.value === true} onChange={(v) => void save(key, v)} ariaLabel={t("settings.integration.toggle", { name })} />
            <p className="text-xs text-muted">{t(`process.channels.about.${kind}`)}</p>
            {errors[key] && <p className="text-xs text-danger">{errors[key]}</p>}
          </Card>
        );
      })}
    </div>
  );
}