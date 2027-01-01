// SPDX-License-Identifier: LicenseRef-ABPM
import { DatabaseZap, Undo2 } from "lucide-react";
import { useState } from "react";
import { Alert, Button, Card, ChoiceField, TextField } from "@/modules/design_system";
import { say, useConnectors } from "@/modules/services/connectors";
import { useLocale, useT } from "@/shared/i18n";
import { KEYS } from "./api";
import { CatalogCommandsCard } from "./CatalogCommandsCard";
import type { PaneProps } from "./RuntimeTabs";

/** Instrukcje dla pomocy AI przy zapytaniach, osobno dla każdego systemu. Bez zmian działa instrukcja z dodatku. Pod
 * nimi polecenia listy tabel i kolumn tych samych systemów. */
export function QueryGuidesCard(props: PaneProps) {
  return (
    <>
      <QueryGuides {...props} />
      <CatalogCommandsCard />
    </>
  );
}

function QueryGuides({ items, errors, save }: PaneProps) {
  const t = useT();
  const locale = useLocale();
  const connectors = useConnectors();
  const [id, setId] = useState<string | null>(null);
  if (!connectors?.length) return null;
  const custom = (items[KEYS.queryGuides]?.value ?? {}) as Record<string, string>;
  const chosen = connectors.find((c) => c.id === (id ?? connectors[0]!.id))!;
  const standard = say(chosen.guide, locale);
  const own = custom[chosen.id];
  const put = (text: string) => {
    const rest = Object.fromEntries(Object.entries(custom).filter(([key]) => key !== chosen.id));
    const clean = text.trim();
    void save(KEYS.queryGuides, clean && clean !== standard.trim() ? { ...rest, [chosen.id]: clean } : rest);
  };
  return (
    <Card title={t("settings.query_guides")} icon={DatabaseZap} info={t("settings.query_guides.info")} collapseKey="settings-query-guides">
      <div className="space-y-1">
        <span className="block text-sm text-muted">{t("svc.connector.system")}</span>
      <ChoiceField
        modal
        label={t("svc.connector.system")}
        value={chosen.id}
        onChange={setId}
        choices={connectors.map((c) => ({ value: c.id, label: say(c.label, locale), detail: custom[c.id] ? t("settings.query_guides.changed") : undefined }))}
      />
      </div>
      <TextField key={`${chosen.id}:${own ?? ""}`} label={t("settings.query_guides.text")} value={own ?? standard} rows={8} onCommit={put} />
      {own && (
        <Button onClick={() => put("")}>
          <Undo2 size={14} aria-hidden />
          {t("settings.query_guides.reset")}
        </Button>
      )}
      {errors[KEYS.queryGuides] && <Alert>{errors[KEYS.queryGuides]}</Alert>}
    </Card>
  );
}
