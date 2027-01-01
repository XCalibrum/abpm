// SPDX-License-Identifier: LicenseRef-ABPM
import { ListTree, Undo2 } from "lucide-react";
import { useEffect, useState } from "react";
import { Button, Card, ChoiceField, ProgressIndicator, TextField } from "@/modules/design_system";
import { say, useConnectors, type CatalogCommand, type Connector } from "@/modules/services/connectors";
import { api, humanMessage } from "@/shared/api";
import { useLocale, useT } from "@/shared/i18n";

/** Polecenia, którymi operacja „Lista tabel i kolumn” czyta system, osobno dla każdego systemu. Bez zmian działają
 * polecenia z dodatku. Zmiana obowiązuje we wszystkich usługach tego systemu. */
export function CatalogCommandsCard() {
  const t = useT();
  const locale = useLocale();
  const loaded = useConnectors();
  const [connectors, setConnectors] = useState<Connector[] | null>(null);
  const [id, setId] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  useEffect(() => setConnectors(loaded?.filter((c) => c.catalog?.length) ?? null), [loaded]);
  if (!connectors?.length) return null;
  const chosen = connectors.find((c) => c.id === (id ?? connectors[0]!.id)) ?? connectors[0]!;

  const put = async (item: CatalogCommand, text: string) => {
    const slot = `${chosen.id}/${item.key}`;
    if (text.trim() === (item.custom || item.default).trim()) return;
    setBusy(slot);
    try {
      const found = await api<Connector>(`/services/connectors/${encodeURIComponent(chosen.id)}/catalog/${encodeURIComponent(item.key)}`, { method: "PUT", body: { text } });
      setConnectors((all) => all?.map((c) => (c.id === chosen.id ? { ...c, catalog: found.catalog, commands: found.commands } : c)) ?? null);
      setErrors((all) => Object.fromEntries(Object.entries(all).filter(([key]) => key !== slot)));
    } catch (e) {
      setErrors((all) => ({ ...all, [slot]: humanMessage(e) }));
    } finally {
      setBusy(null);
    }
  };

  return (
    <Card title={t("settings.catalog_commands")} icon={ListTree} info={t("settings.catalog_commands.info")} collapseKey="settings-catalog-commands">
      <ChoiceField
        modal
        label={t("svc.connector.system")}
        value={chosen.id}
        onChange={setId}
        choices={connectors.map((c) => ({ value: c.id, label: say(c.label, locale), detail: c.catalog?.some((i) => i.custom) ? t("settings.query_guides.changed") : undefined }))}
      />
      {chosen.catalog!.map((item) => {
        const slot = `${chosen.id}/${item.key}`;
        return (
          <div key={slot} className="space-y-1">
            <TextField
              key={`${slot}:${item.custom}`}
              label={say(item.label, locale)}
              info={say(item.hint, locale)}
              value={item.custom || item.default}
              mono
              rows={item.language === "sql" || item.language === "json" ? 5 : 2}
              error={errors[slot]}
              onCommit={(text) => void put(item, text)}
            />
            <ProgressIndicator active={busy === slot} compact />
            {item.custom && busy !== slot && (
              <Button onClick={() => void put(item, "")}>
                <Undo2 size={14} aria-hidden />
                {t("settings.query_guides.reset")}
              </Button>
            )}
          </div>
        );
      })}
    </Card>
  );
}
