// SPDX-License-Identifier: LicenseRef-ABPM
import { DatabaseZap, ListTree, Undo2 } from "lucide-react";
import { useEffect, useState } from "react";
import { Alert, Button, Card, ChoiceField, ProgressIndicator, TextField } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useLocale, useT } from "@/shared/i18n";
import { say, useConnectors, type CatalogCommand, type Connector } from "./connectors";

const GUIDES = "services.query_guides";

/** Ustawienia systemów jednego dodatku (Ustawienia → Dodatki): instrukcja dla pomocy AI przy zapytaniach i polecenia listy
 * tabel i kolumn. Bez zmian działa to, co daje dodatek. Zmiana obowiązuje we wszystkich usługach danego systemu. */
export function ConnectorSettings({ addonId }: { addonId: string }) {
  const loaded = useConnectors();
  const [connectors, setConnectors] = useState<Connector[] | null>(null);
  useEffect(() => setConnectors(loaded?.filter((c) => c.id.startsWith(`${addonId}.`)) ?? null), [loaded, addonId]);
  if (!connectors?.length) return null;
  const replace = (found: Connector) => setConnectors((all) => all?.map((c) => (c.id === found.id ? { ...c, ...found } : c)) ?? null);
  return (
    <div className="space-y-3">
      <QueryGuides connectors={connectors} onSaved={replace} />
      <CatalogCommands connectors={connectors.filter((c) => c.catalog?.length)} onSaved={replace} />
    </div>
  );
}

function SystemChoice({ connectors, value, onChange, changed }: { connectors: Connector[]; value: string; onChange: (id: string) => void; changed: (c: Connector) => boolean }) {
  const t = useT();
  const locale = useLocale();
  return (
    <ChoiceField
      modal
      label={t("svc.connector.system")}
      value={value}
      onChange={onChange}
      choices={connectors.map((c) => ({ value: c.id, label: say(c.label, locale), detail: changed(c) ? t("settings.query_guides.changed") : undefined }))}
    />
  );
}

function QueryGuides({ connectors, onSaved }: { connectors: Connector[]; onSaved: (c: Connector) => void }) {
  const t = useT();
  const locale = useLocale();
  const [id, setId] = useState(connectors[0]!.id);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const chosen = connectors.find((c) => c.id === id) ?? connectors[0]!;
  const standard = say(chosen.guide, locale);
  const own = chosen.guide_custom ?? "";

  const put = async (text: string) => {
    const clean = text.trim();
    if (clean === (own || standard).trim()) return;
    setBusy(true);
    setError(null);
    try {
      // ustawienie trzyma instrukcje wszystkich systemów, więc zmienia się jeden wpis w aktualnej wartości
      const { items } = await api<{ items: { key: string; value: unknown }[] }>("/settings");
      const all = (items.find((i) => i.key === GUIDES)?.value ?? {}) as Record<string, string>;
      const rest = Object.fromEntries(Object.entries(all).filter(([key]) => key !== chosen.id));
      const kept = clean && clean !== standard.trim() ? clean : "";
      await api(`/settings/${GUIDES}`, { method: "PUT", body: { value: kept ? { ...rest, [chosen.id]: kept } : rest } });
      onSaved({ ...chosen, guide_custom: kept });
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card title={t("settings.query_guides")} icon={DatabaseZap} info={t("settings.query_guides.info")} collapseKey="settings-query-guides">
      <SystemChoice connectors={connectors} value={chosen.id} onChange={setId} changed={(c) => !!c.guide_custom} />
      <TextField key={`${chosen.id}:${own}`} label={t("settings.query_guides.text")} value={own || standard} rows={8} onCommit={(text) => void put(text)} />
      <ProgressIndicator active={busy} compact />
      {own && !busy && (
        <Button onClick={() => void put("")}>
          <Undo2 size={14} aria-hidden />
          {t("settings.query_guides.reset")}
        </Button>
      )}
      {error && <Alert>{error}</Alert>}
    </Card>
  );
}

function CatalogCommands({ connectors, onSaved }: { connectors: Connector[]; onSaved: (c: Connector) => void }) {
  const t = useT();
  const locale = useLocale();
  const [id, setId] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  if (!connectors.length) return null;
  const chosen = connectors.find((c) => c.id === id) ?? connectors[0]!;

  const put = async (item: CatalogCommand, text: string) => {
    const slot = `${chosen.id}/${item.key}`;
    if (text.trim() === (item.custom || item.default).trim()) return;
    setBusy(slot);
    try {
      const found = await api<Connector>(`/services/connectors/${encodeURIComponent(chosen.id)}/catalog/${encodeURIComponent(item.key)}`, { method: "PUT", body: { text } });
      onSaved({ ...chosen, catalog: found.catalog, commands: found.commands });
      setErrors((all) => Object.fromEntries(Object.entries(all).filter(([key]) => key !== slot)));
    } catch (e) {
      setErrors((all) => ({ ...all, [slot]: humanMessage(e) }));
    } finally {
      setBusy(null);
    }
  };

  return (
    <Card title={t("settings.catalog_commands")} icon={ListTree} info={t("settings.catalog_commands.info")} collapseKey="settings-catalog-commands">
      <SystemChoice connectors={connectors} value={chosen.id} onChange={setId} changed={(c) => !!c.catalog?.some((i) => i.custom)} />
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
