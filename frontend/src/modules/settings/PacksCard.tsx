// SPDX-License-Identifier: LicenseRef-ABPM
import { Package, RefreshCw } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Button, Card, LinkButton, Switch } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";

interface PortalState {
  online: boolean;
  fetched_at: string | null;
  error: string | null;
}

/** „Gotowe paczki i integracje”: opcjonalne pobieranie katalogu z portalu, stan, data i wejście do katalogu. */
export function PacksCard({ enabled, error, onToggle }: { enabled: boolean; error?: string | null; onToggle: (v: boolean) => Promise<boolean> }) {
  const t = useT();
  const [state, setState] = useState<PortalState | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const load = useCallback(
    (refresh: boolean) =>
      api<PortalState>(`/mcp/portal?limit=1${refresh ? "&refresh=true" : ""}`).then(
        (r) => (setState(r), setProblem(null)),
        (e: unknown) => setProblem(humanMessage(e)),
      ),
    [],
  );
  useEffect(() => {
    void load(false);
  }, [load, enabled]);

  const status = !enabled ? t("settings.packs.off") : state?.error ? state.error : t("settings.packs.ok");
  return (
    <Card title={t("settings.packs")} icon={Package} collapseKey="settings-packs">
      <p className="text-sm text-muted">{t("settings.packs.note")}</p>
      <Switch
        checked={enabled}
        onChange={(v) => void onToggle(v).then(() => load(false))}
        label={t("settings.packs.online")}
      />
      {error && <p className="text-xs text-danger">{error}</p>}
      <dl className="grid gap-1 text-sm">
        <div className="flex flex-wrap justify-between gap-2">
          <dt className="text-muted">{t("settings.packs.state")}</dt>
          <dd data-testid="packs-state">{problem ?? status}</dd>
        </div>
        <div className="flex flex-wrap justify-between gap-2">
          <dt className="text-muted">{t("settings.packs.last")}</dt>
          <dd>{state?.fetched_at ? new Date(state.fetched_at).toLocaleString() : t("settings.packs.never")}</dd>
        </div>
      </dl>
      <div className="flex flex-wrap gap-2">
        <LinkButton to="/config/mcp/portal">
          <Package size={14} aria-hidden />
          {t("portal.title")}
        </LinkButton>
        <Button variant="ghost" disabled={!enabled} onClick={() => void load(true)}>
          <RefreshCw size={14} aria-hidden />
          {t("portal.refresh")}
        </Button>
      </div>
    </Card>
  );
}
