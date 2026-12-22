// SPDX-License-Identifier: LicenseRef-ABPM
import { AppWindow } from "lucide-react";
import { Card, InfoTip, Switch, TextField } from "@/modules/design_system";
import { useT } from "@/shared/i18n";
import { KEYS, type SettingItem } from "./api";

/** klienci, których adresy powrotu wpisuje administrator (ośmiornica na pulpicie ma adres lokalny) */
const REDIRECTS = [
  { key: KEYS.extRedirectsOutlook, name: "Outlook", kind: "mail" },
  { key: KEYS.extRedirectsGmail, name: "Gmail", kind: "gmail" },
  { key: KEYS.extRedirectsSalesforce, name: "Salesforce", kind: "salesforce" },
];

/** kanały aplikacji: klucz ustawienia globalnego i jedno zdanie, co daje (tekst z i18n kanałów procesu) */
const CHANNELS: { key: string; kind: "desktop" | "mobile" | "mail" | "salesforce" }[] = [
  { key: KEYS.extChannelsDesktop, kind: "desktop" },
  { key: KEYS.extChannelsMobile, kind: "mobile" },
  { key: KEYS.extChannelsMail, kind: "mail" },
  { key: KEYS.extChannelsSalesforce, kind: "salesforce" },
];

/** funkcje aplikacji na pulpicie i na telefonie, które włącza administrator (domyślnie wyłączone) */
const FEATURES: Partial<Record<string, { key: string; name: string }[]>> = {
  desktop: [
    { key: KEYS.extDesktopTasks, name: "tasks" },
    { key: KEYS.extDesktopFiles, name: "files" },
    { key: KEYS.extDesktopAgents, name: "agents" },
  ],
  mobile: [
    { key: KEYS.extMobileTasks, name: "tasks" },
    { key: KEYS.extMobileFiles, name: "files" },
    { key: KEYS.extMobileAgents, name: "agents" },
    { key: KEYS.extMobilePush, name: "push" },
  ],
};

/**
 * Karta „Aplikacje zewnętrzne” (Ustawienia → System): włączenie API dla aplikacji, cztery kanały (pulpit, telefon,
 * poczta, Salesforce) jako przełączniki z jednym zdaniem o tym, co dają, oraz adresy (strona zgody, powroty, CORS, most).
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
          <div className="ml-11 space-y-3 border-l border-border pl-4">
            <TextField label={t("settings.ext.web_url")} info={t("settings.ext.web_url.info")} placeholder="https://xbpm.firma.pl" value={text(KEYS.extWebUrl)} onCommit={commit(KEYS.extWebUrl)} error={errors[KEYS.extWebUrl]} />
          </div>
          {CHANNELS.map(({ key, kind }) => {
            const on = items[key]?.value === true;
            const redirects = REDIRECTS.filter((r) => r.kind === kind || (kind === "mail" && r.kind === "gmail"));
            const bridge = kind !== "desktop" && items[KEYS.bridgeEnabled]?.value === true;
            return (
              <section key={key} className="space-y-2 rounded-md border border-border p-3">
                <Switch checked={on} onChange={(v) => void save(key, v)} label={t(`process.channels.kind.${kind}`)} ariaLabel={t("settings.ext.channel", { name: t(`process.channels.kind.${kind}`) })} />
                <p className="text-xs text-muted">{t(`process.channels.about.${kind}`)}</p>
                {errors[key] && <p className="text-xs text-danger">{errors[key]}</p>}
                {on && (
                  <div className="space-y-3 border-l border-border pl-4">
                    {redirects.map((r) => (
                      <TextField key={r.key} label={t("settings.ext.redirects", { name: r.name })} info={t("settings.ext.redirects.info")} rows={2} mono value={text(r.key)} onCommit={commit(r.key)} error={errors[r.key]} />
                    ))}
                    {FEATURES[kind]?.map((f) => (
                      <span key={f.key} className="flex items-center gap-1">
                        <Switch checked={items[f.key]?.value === true} onChange={(v) => void save(f.key, v)} label={t(`settings.ext.${kind}.${f.name}`)} />
                        <InfoTip text={t(`settings.ext.${kind}.${f.name}.info`)} label={t(`settings.ext.${kind}.${f.name}`)} />
                      </span>
                    ))}
                    {kind === "mail" && (
                      <TextField label={t("settings.ext.cors")} info={t("settings.ext.cors.info")} rows={2} mono value={text(KEYS.extCors)} onCommit={commit(KEYS.extCors)} error={errors[KEYS.extCors]} />
                    )}
                    {bridge && (
                      <span className="flex items-center gap-1">
                        <Switch checked={items[KEYS.extBridge]?.value === true} onChange={(v) => void save(KEYS.extBridge, v)} label={t("settings.ext.bridge")} />
                        <InfoTip text={t("settings.ext.bridge.info")} label={t("settings.ext.bridge")} />
                      </span>
                    )}
                    {kind === "desktop" && items[KEYS.bridgeEnabled]?.value === true && (
                      <span className="flex items-center gap-1">
                        <Switch checked={items[KEYS.extDesktopWebBridge]?.value === true} onChange={(v) => void (v && items[KEYS.extBridge]?.value !== true ? save(KEYS.extBridge, true) : Promise.resolve(true)).then(() => save(KEYS.extDesktopWebBridge, v))} label={t("settings.ext.desktop.web_bridge")} />
                        <InfoTip text={t("settings.ext.desktop.web_bridge.info")} label={t("settings.ext.desktop.web_bridge")} />
                      </span>
                    )}
                    {kind === "desktop" && items[KEYS.extDesktopWebBridge]?.value === true && text(KEYS.bridgeUrl) && (
                      <p className="text-xs text-muted">
                        {t("settings.ext.desktop.web_bridge.link")} <span className="select-all font-mono">{`${text(KEYS.bridgeUrl).replace(/\/+$/, "")}/desktop/`}</span>
                      </p>
                    )}
                  </div>
                )}
              </section>
            );
          })}
        </>
      )}
    </Card>
  );
}
