// SPDX-License-Identifier: LicenseRef-ABPM
/** Wyzwalacze rekordów w edytorze obiektu: lista z przełącznikiem włączenia, dodanie i zmiana w podwidoku. */
import { AlertTriangle, Pencil, Plus, Trash2, Workflow } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Alert, Card, ConfirmDialog, LinkButton, Switch, Editing, useReadOnly } from "@/modules/design_system";
import { api, ApiError, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { triggerBody, type RecordTrigger } from "./recordTriggers";

const ICON_BTN = "grid h-7 w-7 shrink-0 place-items-center rounded-md text-muted hover:bg-raised hover:text-text";

/** Wyzwalacze zapisują się od razu (poza szkicem pól), dlatego karta jest tylko przy zapisanym obiekcie. */
export function RecordTriggersCard({ objectId }: { objectId: string }) {
  const t = useT();
  const readOnly = useReadOnly();
  const [items, setItems] = useState<RecordTrigger[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [deleting, setDeleting] = useState<RecordTrigger | null>(null);
  const base = `/config/objects/${objectId}/record-triggers`;
  const load = useCallback(() => {
    api<{ items: RecordTrigger[] }>(`/objects/${objectId}/record-triggers`).then(
      (r) => setItems(r.items),
      (e: unknown) => setError(humanMessage(e)),
    );
  }, [objectId]);
  useEffect(load, [load]);

  const toggle = async (item: RecordTrigger, enabled: boolean) => {
    setError(null);
    try {
      await api(`/objects/${objectId}/record-triggers/${item.id}`, { method: "PUT", body: { ...triggerBody(item), enabled } });
    } catch (e) {
      const issues = e instanceof ApiError ? e.issues.map((i) => i.message) : [];
      setError(issues[0] ?? humanMessage(e));
    }
    load();
  };
  const remove = async () => {
    try {
      await api(`/objects/${objectId}/record-triggers/${deleting!.id}`, { method: "DELETE" });
      load();
    } catch (e) {
      setError(humanMessage(e));
    }
    setDeleting(null);
  };

  return (
    <Card
      title={t("rtrigger.title")}
      icon={Workflow}
      info={t("rtrigger.hint")}
      collapseKey="object.record_triggers"
      actions={
        <Editing><LinkButton to={`${base}/new`} variant="ghost">
          <Plus size={14} aria-hidden />
          {t("rtrigger.add")}
        </LinkButton></Editing>
      }
    >
      {error && <Alert>{error}</Alert>}
      {items.length === 0 ? (
        <p className="text-sm text-muted">{t("rtrigger.empty")}</p>
      ) : (
        <ul className="space-y-1.5">
          {items.map((r) => (
            <li key={r.id} className="flex items-center gap-2 rounded-lg border border-border bg-surface px-2 py-1.5 text-sm">
              <Switch disabled={readOnly} checked={r.enabled} ariaLabel={`${t("rtrigger.enabled")}: ${r.label}`} onChange={(on) => void toggle(r, on)} />
              <Link to={`${base}/${r.id}`} className="min-w-0 flex-1">
                <span className="block truncate font-medium">{r.label}</span>
                {r.problems.length ? (
                  <span className="flex items-center gap-1 text-xs text-warning" title={r.problems.join("\n")}>
                    <AlertTriangle size={12} aria-hidden className="shrink-0" />
                    <span className="truncate">{r.problems[0]}</span>
                  </span>
                ) : (
                  <span className="block truncate text-xs text-muted">
                    {t(`rtrigger.event.${r.event}`)} · {r.process_name}
                  </span>
                )}
              </Link>
              <Editing><Link to={`${base}/${r.id}`} aria-label={`${t("rtrigger.edit")}: ${r.label}`} title={t("rtrigger.edit")} className={ICON_BTN}>
                <Pencil size={14} aria-hidden />
              </Link></Editing>
              <Editing><button type="button" aria-label={`${t("rtrigger.delete")}: ${r.label}`} title={t("rtrigger.delete")} onClick={() => setDeleting(r)} className={`${ICON_BTN} hover:text-danger`}>
                <Trash2 size={14} aria-hidden />
              </button></Editing>
            </li>
          ))}
        </ul>
      )}
      <ConfirmDialog open={!!deleting} onOpenChange={(o) => !o && setDeleting(null)} title={t("rtrigger.delete_title")} message={t("rtrigger.delete_confirm", { name: deleting?.label ?? "" })} confirmLabel={t("common.delete")} onConfirm={remove} />
    </Card>
  );
}
