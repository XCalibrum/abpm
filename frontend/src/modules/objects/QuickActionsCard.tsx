// SPDX-License-Identifier: LicenseRef-ABPM
/** Szybkie akcje w edytorze obiektu: lista z kolejnością w menu rekordu, dodanie i zmiana w podwidoku. */
import { AlertTriangle, ArrowDown, ArrowUp, Pencil, Plus, Trash2, Zap } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Alert, Card, ConfirmDialog, LinkButton, Editing, useReadOnly } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { LocalizedText } from "@/shared/LocalizedText";
import { useT } from "@/shared/i18n";
import { quickIcon, type QuickAction } from "./quickActions";

const ICON_BTN = "grid h-7 w-7 shrink-0 place-items-center rounded-md text-muted hover:bg-raised hover:text-text disabled:opacity-30";

/** Akcje zapisują się od razu (poza szkicem pól), dlatego karta jest tylko przy zapisanym obiekcie. */
export function QuickActionsCard({ objectId }: { objectId: string }) {
  const t = useT();
  const readOnly = useReadOnly();
  const [items, setItems] = useState<QuickAction[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [deleting, setDeleting] = useState<QuickAction | null>(null);
  const base = `/config/objects/${objectId}/quick-actions`;
  const load = useCallback(() => {
    api<{ items: QuickAction[] }>(`/objects/${objectId}/quick-actions`).then(
      (r) => setItems(r.items),
      (e: unknown) => setError(humanMessage(e)),
    );
  }, [objectId]);
  useEffect(load, [load]);

  const move = async (index: number, step: number) => {
    const next = [...items];
    [next[index], next[index + step]] = [next[index + step]!, next[index]!];
    setItems(next);
    try {
      await api(`/objects/${objectId}/quick-actions/order`, { method: "PUT", body: { ids: next.map((a) => a.id) } });
    } catch (e) {
      setError(humanMessage(e));
      load();
    }
  };
  const remove = async () => {
    try {
      await api(`/objects/${objectId}/quick-actions/${deleting!.id}`, { method: "DELETE" });
      load();
    } catch (e) {
      setError(humanMessage(e));
    }
    setDeleting(null);
  };

  return (
    <Card
      title={t("quick.title")}
      icon={Zap}
      info={t("quick.hint")}
      collapseKey="object.quick_actions"
      actions={
        <Editing><LinkButton to={`${base}/new`} variant="ghost">
          <Plus size={14} aria-hidden />
          {t("quick.add")}
        </LinkButton></Editing>
      }
    >
      {error && <Alert>{error}</Alert>}
      {items.length === 0 ? (
        <p className="text-sm text-muted">{t("quick.empty")}</p>
      ) : (
        <ul className="space-y-1.5">
          {items.map((a, i) => {
            const Icon = quickIcon(a.icon);
            return (
              <li key={a.id} className="flex items-center gap-2 rounded-lg border border-border bg-surface px-2 py-1.5 text-sm">
                <span className="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-accent/15 text-accent">
                  <Icon size={16} aria-hidden />
                </span>
                <Link to={`${base}/${a.id}`} className="min-w-0 flex-1">
                  <span className="block truncate font-medium"><LocalizedText refKey={`objaction:${a.id}:label`} fallback={a.label} /></span>
                  {a.problems.length ? (
                    <span className="flex items-center gap-1 text-xs text-warning" title={a.problems.join("\n")}>
                      <AlertTriangle size={12} aria-hidden className="shrink-0" />
                      <span className="truncate">{a.problems[0]}</span>
                    </span>
                  ) : (
                    <span className="block truncate text-xs text-muted">{a.process_name}</span>
                  )}
                </Link>
                {!readOnly && items.length > 1 && (
                  <>
                    <button type="button" aria-label={`${t("quick.up")}: ${a.label}`} title={t("quick.up")} disabled={i === 0} onClick={() => void move(i, -1)} className={ICON_BTN}>
                      <ArrowUp size={14} aria-hidden />
                    </button>
                    <button type="button" aria-label={`${t("quick.down")}: ${a.label}`} title={t("quick.down")} disabled={i === items.length - 1} onClick={() => void move(i, 1)} className={ICON_BTN}>
                      <ArrowDown size={14} aria-hidden />
                    </button>
                  </>
                )}
                <Editing><Link to={`${base}/${a.id}`} aria-label={`${t("quick.edit")}: ${a.label}`} title={t("quick.edit")} className={ICON_BTN}>
                  <Pencil size={14} aria-hidden />
                </Link></Editing>
                <Editing><button type="button" aria-label={`${t("quick.delete")}: ${a.label}`} title={t("quick.delete")} onClick={() => setDeleting(a)} className={`${ICON_BTN} hover:text-danger`}>
                  <Trash2 size={14} aria-hidden />
                </button></Editing>
              </li>
            );
          })}
        </ul>
      )}
      <ConfirmDialog open={!!deleting} onOpenChange={(o) => !o && setDeleting(null)} title={t("quick.delete_title")} message={t("quick.delete_confirm", { name: deleting?.label ?? "" })} confirmLabel={t("common.delete")} onConfirm={remove} />
    </Card>
  );
}
