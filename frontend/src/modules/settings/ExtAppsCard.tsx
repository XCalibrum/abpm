// SPDX-License-Identifier: LicenseRef-ABPM
import { AppWindow } from "lucide-react";
import { Card, InfoTip, Switch, TextField } from "@/modules/design_system";
import { useT } from "@/shared/i18n";
import { KEYS, type SettingItem } from "./api";

/** klienci, których adresy powrotu wpisuje administrator (ośmiornica na pulpicie ma adres lokalny) */
const REDIRECTS = [
  { key: KEYS.extRedirectsOutlook, name: "Outlook" },
  { key: KEYS.extRedirectsGmail, name: "Gmail" },
  { key: KEYS.extRedirectsSalesforce, name: "Salesforce" },
];

/** kanały aplikacji: klucz ustawienia globalnego i jedno zdanie, co daje (tekst z i18n kanałów procesu) */
const CHANNELS: { key: string; kind: "desktop" | "mail" | "salesforce" }[] = [
  { key: KEYS.extChannelsDesktop, kind: "desktop" },
  { key: KEYS.extChannelsMail, kind: "mail" },
  { key: KEYS.extChannelsSalesforce, kind: "salesforce" },
];

/**
 * Karta „Aplikacje zewnętrzne” (Ustawienia → System): włączenie API dla aplikacji, trzy kanały (pulpit, poczta,
 * Salesforce) jako przełączniki z jednym zdaniem o tym, co dają, oraz adresy (strona zgody, powroty, CORS, most).
 * Wyłączony kanał chowa wybór w edytorze procesu i wycina procesy tego kanału z API aplikacji.
 */
export function ExtAppsCard({ items, errors, save }: { items: Record<string, SettingItem>; errors: Record<string, string | null>; save: (key: string, value: unknown) => Promise<boolean> }) {
  const t = useT();
  const text = (key: string) => String(items[key]?.value ?? "");
  const commit = (key: string) => (v: string) => void save(key, v.trim());
  const enabled = items[KEYS.extEnabled]?.value === true;
  return (
    <Card title={t("settings.ext")} icon={AppWindow} info={t("settings.ext.info")} collapseKey="settings-ext">
      <Switch checked={enabled} onChange={(v) => void save(KEYS.extEnabled, v)} label={t("settings.ext.enabled")} />
      {errors[KEYS.extEnabled] && <p className="text-xs text-danger">{errors[KEYS.extEnabled]}</p>}
      {enabled && (
        <>
          <div className="space-y-1">
            {CHANNELS.map(({ key, kind }) => (
              <div key={key}>
                <Switch checked={items[key]?.value === true} onChange={(v) => void save(key, v)} ariaLabel={t("settings.ext.channel", { name: t(`process.channels.kind.${kind}`) })} />
                <p className="ml-11 text-xs text-muted">{t(`process.channels.about.${kind}`)}</p>
                {errors[key] && <p className="ml-11 text-xs text-danger">{errors[key]}</p>}
              </div>
            ))}
          </div>
          <TextField label={t("settings.ext.web_url")} info={t("settings.ext.web_url.info")} placeholder="https://xbpm.firma.pl" value={text(KEYS.extWebUrl)} onCommit={commit(KEYS.extWebUrl)} error={errors[KEYS.extWebUrl]} />
          {REDIRECTS.map((r) => (
            <TextField key={r.key} label={t("settings.ext.redirects", { name: r.name })} info={t("settings.ext.redirects.info")} rows={2} mono value={text(r.key)} onCommit={commit(r.key)} error={errors[r.key]} />
          ))}
          <TextField label={t("settings.ext.cors")} info={t("settings.ext.cors.info")} rows={2} mono value={text(KEYS.extCors)} onCommit={commit(KEYS.extCors)} error={errors[KEYS.extCors]} />
          {items[KEYS.bridgeEnabled]?.value === true && (
            <span className="flex items-center gap-1">
              <Switch checked={items[KEYS.extBridge]?.value === true} onChange={(v) => void save(KEYS.extBridge, v)} label={t("settings.ext.bridge")} />
              <InfoTip text={t("settings.ext.bridge.info")} label={t("settings.ext.bridge")} />
            </span>
          )}
        </>
      )}
    </Card>
  );
}
