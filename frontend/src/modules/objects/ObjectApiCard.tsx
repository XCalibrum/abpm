// SPDX-License-Identifier: LicenseRef-ABPM
import { Plug, Plus } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Alert, Card, LinkButton, ProgressIndicator, RelatedList, Switch, Editing } from "@/modules/design_system";
import { useCurrentUser } from "@/modules/shell";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";

interface Client {
  id: string;
  name: string;
}

/** Karta „API” obiektu: czy inne systemy mogą pobierać jego rekordy i którzy klienci API mają dostęp. */
export function ObjectApiCard({ objectId, objectKey, enabled, published }: { objectId: string; objectKey: string; enabled: boolean; published: boolean }) {
  const t = useT();
  const { can } = useCurrentUser();
  const admin = can("settings.manage");
  const [on, setOn] = useState(enabled);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [clients, setClients] = useState<Client[] | null>(null);
  const [globallyOff, setGloballyOff] = useState(false);
  useEffect(() => setOn(enabled), [enabled]);

  const load = useCallback(() => {
    if (!admin) return;
    api<{ items: Client[] }>(`/ext/api-clients?object_id=${objectId}`).then((r) => setClients(r.items), (e: unknown) => setError(humanMessage(e)));
    api<{ items: { key: string; value: unknown }[] }>("/settings").then(
      (r) => setGloballyOff(r.items.some((i) => i.key === "external_api.enabled" && i.value !== true)),
      () => setGloballyOff(false),
    );
  }, [admin, objectId]);
  useEffect(() => {
    if (on) load();
  }, [on, load]);

  const toggle = async (next: boolean) => {
    setBusy(true);
    setError(null);
    try {
      await api(`/objects/${objectId}/api`, { method: "PUT", body: { enabled: next } });
      setOn(next);
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };
  const detach = async (id: string) => {
    try {
      await api(`/ext/api-clients/${id}/objects/${objectId}`, { method: "DELETE" });
      load();
    } catch (e) {
      setError(humanMessage(e));
    }
  };

  return (
    <>
      <Card title={t("obj.api")} icon={Plug} info={t("obj.api.info")} collapseKey="object.api">
        <Switch checked={on} onChange={(v) => void toggle(v)} label={t("obj.api.enabled")} disabled={busy} />
        <ProgressIndicator active={busy || (on && admin && !clients && !error)} />
        {error && <Alert>{error}</Alert>}
        {on && (
          <>
            {!published && <p className="text-sm text-muted">{t("obj.api.unpublished")}</p>}
            {globallyOff && <p className="text-sm text-muted">{t("obj.api.off_globally")}</p>}
            <p className="text-sm">
              <span className="text-muted">{t("obj.api.records")}: </span>
              <code className="select-all break-all font-mono text-xs">{`${window.location.origin}/api/ext/v1/objects/${objectKey}/records`}</code>
            </p>
          </>
        )}
      </Card>
      {on && admin && clients && (
        <RelatedList
          label={t("obj.api.clients")}
          collapseKey="object.api.clients"
          empty={t("obj.api.no_clients")}
          actions={
            <Editing><LinkButton to="/settings?tab=system&api_client=new" variant="ghost">
              <Plus size={14} aria-hidden />
              {t("obj.api.manage")}
            </LinkButton></Editing>
          }
          items={clients.map((c) => ({ id: c.id, name: c.name, to: `/settings?tab=system&api_client=${c.id}`, onRemove: () => void detach(c.id), removeLabel: t("obj.api.detach", { name: c.name }) }))}
        />
      )}
    </>
  );
}
