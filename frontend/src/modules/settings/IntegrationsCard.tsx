// SPDX-License-Identifier: LicenseRef-ABPM
import { Fragment } from "react";
import { Puzzle } from "lucide-react";
import { Card, Switch } from "@/modules/design_system";
import { useT } from "@/shared/i18n";
import { KEYS, type SettingItem } from "./api";

const KINDS = ["desktop", "mail", "salesforce"] as const;
const KEY_OF: Record<(typeof KINDS)[number], string> = {
  desktop: KEYS.extChannelsDesktop,
  mail: KEYS.extChannelsMail,
  salesforce: KEYS.extChannelsSalesforce,
};

/** Globalne integracje: „Dostępny w aplikacjach” procesu. Wyłączona integracja chowa kanał w edytorze procesu i wycina procesy tego kanału z API aplikacji. */
export function IntegrationsCard({ items, errors, save }: { items: Record<string, SettingItem>; errors: Record<string, string | null>; save: (key: string, value: unknown) => Promise<boolean> }) {
  const t = useT();
  return (
    <Card title={t("settings.tab.integrations")} icon={Puzzle} info={t("settings.integrations.info")} collapseKey="settings-integrations">
      {KINDS.map((kind) => {
        const key = KEY_OF[kind];
        return (
          <Fragment key={key}>
            <Switch checked={items[key]?.value === true} onChange={(v) => void save(key, v)} label={t(`process.channels.kind.${kind}`)} />
            {errors[key] && <p className="text-xs text-danger">{errors[key]}</p>}
          </Fragment>
        );
      })}
    </Card>
  );
}