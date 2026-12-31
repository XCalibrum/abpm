// SPDX-License-Identifier: LicenseRef-ABPM
/** Listy powiązane w kreatorze obiektu: element palety „Dane”, bloczki pod sekcjami i okno ustawień. */
import { ListTree, Pencil, Trash2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Alert, AutoSaveStatus, Button, ConfirmDialog, Modal, useAutoSave } from "@/modules/design_system";
import type { RecordMode } from "@/modules/forms";
import { api, humanMessage } from "@/shared/api";
import { LocalizedText } from "@/shared/LocalizedText";
import { useT } from "@/shared/i18n";
import type { RelatedListDef } from "./related";
import { RelatedFields, useRelatedForm } from "./RelatedFields";

const ICON_BTN = "grid h-7 w-7 shrink-0 place-items-center rounded-md text-muted hover:bg-raised hover:text-text";

function RelatedDialog({ objectId, relatedId, onSaved, onClose }: { objectId: string; relatedId: string; onSaved: () => void; onClose: () => void }) {
  const t = useT();
  const form = useRelatedForm(objectId, relatedId);
  const save = async () => {
    const ok = await form.save();
    if (ok) onSaved();
    return ok;
  };
  const auto = useAutoSave(form.editing && form.loaded ? [form.name, form.source, form.columns, [...form.links], form.runAction] : null, save);
  const title = t(form.editing ? "obj.related.edit" : "obj.related.new");
  return (
    <Modal open onOpenChange={(open) => !open && onClose()} title={title} icon={ListTree}>
      <div className="space-y-4">
        {form.errors.map((m) => (
          <Alert key={m}>{m}</Alert>
        ))}
        <RelatedFields form={form} />
        {form.editing ? (
          <div className="flex justify-end gap-2">
            <AutoSaveStatus state={auto.state} onRetry={() => void auto.flush()} />
          </div>
        ) : (
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => onClose()}>
              {t("common.cancel")}
            </Button>
            <Button variant="primary" busy={form.busy} onClick={() => void save().then((ok) => ok && onClose())}>
              {t("agent.create")}
            </Button>
          </div>
        )}
      </div>
    </Modal>
  );
}

/**
 * Listy zapisują się od razu (nie są częścią szkicu pól), dlatego wymagają zapisanego obiektu (`objectId`).
 * `related` trafia do kreatora, `dialogs` obok niego.
 */
export function useRelatedBlocks(objectId: string | null) {
  const t = useT();
  const [lists, setLists] = useState<RelatedListDef[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [editing, setEditing] = useState<string | null>(null);
  const [deleting, setDeleting] = useState<RelatedListDef | null>(null);
  const load = useCallback(() => {
    if (!objectId) return;
    api<{ items?: RelatedListDef[] }>(`/objects/${objectId}/related-lists`).then(
      (r) => setLists(r.items ?? []),
      (e: unknown) => setError(humanMessage(e)),
    );
  }, [objectId]);
  useEffect(load, [load]);

  const remove = async () => {
    try {
      await api(`/objects/${objectId}/related-lists/${deleting!.id}`, { method: "DELETE" });
      load();
    } catch (e) {
      setError(humanMessage(e));
    }
    setDeleting(null);
  };

  const blocks = (error || lists.length > 0) && (
    <section aria-label={t("obj.related.title")} className="space-y-1.5 rounded-lg border border-border p-2">
      <h4 className="px-1 text-sm font-semibold">{t("obj.related.title")}</h4>
      {error && <Alert>{error}</Alert>}
      <ul className="space-y-1.5">
        {lists.map((list) => (
          <li key={list.id} className="flex items-center gap-2 rounded-lg border border-border bg-surface px-2 py-1.5 text-sm">
            <ListTree size={15} aria-hidden className="shrink-0 text-accent" />
            <button type="button" aria-haspopup="dialog" onClick={() => setEditing(list.id)} className="flex min-w-0 flex-1 items-center gap-2 text-left">
              <span className="min-w-0 flex-1 truncate"><LocalizedText refKey={`objrel:${list.id}:name`} fallback={list.name} /></span>
              <span className={list.broken ? "shrink-0 text-xs text-warning" : "shrink-0 text-xs text-muted"}>{list.broken ? t("obj.related.broken") : list.child_name}</span>
            </button>
            <button type="button" aria-label={`${t("obj.related.edit")}: ${list.name}`} title={t("obj.related.edit")} onClick={() => setEditing(list.id)} className={ICON_BTN}>
              <Pencil size={14} aria-hidden />
            </button>
            <button type="button" aria-label={`${t("obj.related.delete")}: ${list.name}`} title={t("obj.related.delete")} onClick={() => setDeleting(list)} className={`${ICON_BTN} hover:text-danger`}>
              <Trash2 size={14} aria-hidden />
            </button>
          </li>
        ))}
      </ul>
    </section>
  );

  const related: NonNullable<RecordMode["related"]> = { onAdd: () => setEditing("new"), disabledHint: objectId ? undefined : t("obj.related.save_first"), blocks };
  const dialogs = objectId && (
    <>
      {editing && (
        <RelatedDialog
          objectId={objectId}
          relatedId={editing}
          onSaved={load}
          onClose={() => setEditing(null)}
        />
      )}
      <ConfirmDialog open={!!deleting} onOpenChange={(o) => !o && setDeleting(null)} title={t("obj.related.delete_title")} message={t("obj.related.delete_confirm", { name: deleting?.name ?? "" })} confirmLabel={t("common.delete")} onConfirm={remove} />
    </>
  );
  return { related, dialogs };
}
