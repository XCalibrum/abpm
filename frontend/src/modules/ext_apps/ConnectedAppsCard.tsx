// SPDX-License-Identifier: LicenseRef-ABPM
import { AppWindow, Unplug } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Alert, Button, Card, ConfirmDialog } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { appName } from "./appName";
import { ServerQr } from "./ServerQr";

export interface Grant {
  id: string;
  client_id: string;
  name: string;
  scopes: string[];
  device: string;
  created_at: string;
  last_used_at: string | null;
}

const when = (iso: string) => new Date(iso).toLocaleString(undefined, { dateStyle: "short", timeStyle: "short" });

/** „Połączone aplikacje” w Moich ustawieniach: aplikacje z dostępem do konta i odebranie dostępu (od razu). */
export function ConnectedAppsCard({ userId }: { userId?: string } = {}) {
  const base = userId ? `/ext/users/${encodeURIComponent(userId)}/grants` : "/ext/grants";
  const t = useT();
  const [items, setItems] = useState<Grant[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [revoking, setRevoking] = useState<Grant | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    api<{ items: Grant[] }>(base).then(
      (r) => setItems(r.items),
      (e: unknown) => setError(humanMessage(e)),
    );
  }, [base]);
  useEffect(load, [load]);

  const revoke = async () => {
    if (!revoking) return;
    setBusy(true);
    try {
      await api(`${base}/${encodeURIComponent(revoking.id)}`, { method: "DELETE" });
      setRevoking(null);
      load();
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card title={t("ext.connected")} icon={AppWindow} collapseKey={userId ? "user.apps" : undefined}>
      {error && <Alert>{error}</Alert>}
      {items?.length === 0 && <p className="text-sm text-muted">{t(userId ? "ext.connected.empty_user" : "ext.connected.empty")}</p>}
      {items && items.length > 0 && (
        <ul className="divide-y divide-border">
          {items.map((g) => (
            <li key={g.id} className="flex flex-wrap items-center justify-between gap-3 py-2">
              <div className="min-w-0">
                <p className="text-sm font-medium">{appName(t, g.client_id, g.name)}</p>
                <p className="break-words text-xs text-muted">
                  {[t("ext.connected.since", { date: when(g.created_at) }), g.last_used_at ? t("ext.connected.used", { date: when(g.last_used_at) }) : "", g.device].filter(Boolean).join(" · ")}
                </p>
              </div>
              <Button variant="secondary" aria-label={t("ext.connected.revoke_named", { name: appName(t, g.client_id, g.name) })} onClick={() => setRevoking(g)}>
                <Unplug size={14} aria-hidden />
                {t("ext.connected.revoke")}
              </Button>
            </li>
          ))}
        </ul>
      )}
      {!userId && <ServerQr />}
      <ConfirmDialog
        open={revoking !== null}
        onOpenChange={(open) => !open && setRevoking(null)}
        title={t("ext.connected.revoke")}
        message={t("ext.connected.confirm", { name: revoking ? appName(t, revoking.client_id, revoking.name) : "" })}
        confirmLabel={t("ext.connected.revoke")}
        onConfirm={revoke}
        busy={busy}
      />
    </Card>
  );
}
