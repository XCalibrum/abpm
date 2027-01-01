// SPDX-License-Identifier: LicenseRef-ABPM
import { Package } from "lucide-react";
import { Card, Switch } from "@/modules/design_system";
import { useT } from "@/shared/i18n";

/** „Gotowe paczki i integracje”: jeden przełącznik. Włączony pokazuje w serwerach MCP przycisk katalogu paczek. */
export function PacksCard({ enabled, error, onToggle }: { enabled: boolean; error?: string | null; onToggle: (v: boolean) => Promise<boolean> }) {
  const t = useT();
  return (
    <Card title={t("settings.packs")} icon={Package} collapseKey="settings-packs">
      <Switch checked={enabled} onChange={(v) => void onToggle(v)} label={t("settings.packs.online")} />
      {error && <p className="text-xs text-danger">{error}</p>}
    </Card>
  );
}
