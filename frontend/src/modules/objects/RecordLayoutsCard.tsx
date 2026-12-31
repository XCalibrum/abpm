// SPDX-License-Identifier: LicenseRef-ABPM
/** Układy rekordu w edytorze obiektu: lista w kolejności pierwszeństwa, dodanie i zmiana na podstronie. */
import { ArrowDown, ArrowUp, LayoutTemplate, Pencil, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Alert, Card, ConfirmDialog, describeFilter, LinkButton, Editing, useReadOnly } from "@/modules/design_system";
import { humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { useFilterValues } from "./filterValues";
import type { RecordLayout } from "./layout";
import { saveLayouts, useLayoutOwner, useLiveLayouts } from "./layouts";
import type { ObjectField } from "./ObjectsPage";

const ICON_BTN = "grid h-7 w-7 shrink-0 place-items-center rounded-md text-muted hover:bg-raised hover:text-text disabled:opacity-30";
const NONE: ObjectField[] = [];

/** Zapisuje się od razu (poza szkicem pól), dlatego karta jest tylko przy zapisanym obiekcie. */
export function RecordLayoutsCard({ objectId }: { objectId: string }) {
  const t = useT();
  const readOnly = useReadOnly();
  const { object, error, setError, load } = useLayoutOwner(objectId);
  const [deleting, setDeleting] = useState<RecordLayout | null>(null);
  useLiveLayouts(objectId, load);
  const fields = object?.fields ?? NONE;
  const { valueText } = useFilterValues(fields);
  const layouts = object?.layouts ?? [];
  const base = `/config/objects/${objectId}/layouts`;
  const words = { and: t("filter.word.and"), or: t("filter.word.or"), contains: t("obj.op.contains"), missing: t("filter.choose_field") };
  const summary = (l: RecordLayout) => (l.when?.items.length ? describeFilter(l.when, (k) => fields.find((f) => f.key === k)?.label ?? k, valueText, words) : "");

  const store = async (next: RecordLayout[]) => {
    try {
      await saveLayouts(objectId, next, object?.layouts_revision ? `?base=${object.layouts_revision}` : "");
      setError(null);
    } catch (e) {
      setError(humanMessage(e));
    }
    load();
  };
  const move = (index: number, step: number) => {
    const next = [...layouts];
    [next[index], next[index + step]] = [next[index + step]!, next[index]!];
    void store(next);
  };

  return (
    <Card
      title={t("obj.layouts")}
      icon={LayoutTemplate}
      info={t("obj.layouts.hint")}
      collapseKey="object.layouts"
      actions={
        <Editing><LinkButton to={`${base}/_new`} variant="ghost">
          <Plus size={14} aria-hidden />
          {t("obj.layout.add")}
        </LinkButton></Editing>
      }
    >
      {error && <Alert>{error}</Alert>}
      {layouts.length === 0 ? (
        <p className="text-sm text-muted">{t("obj.layouts.empty")}</p>
      ) : (
        <ul className="space-y-1.5">
          {layouts.map((l, i) => (
            <li key={l.key} className="flex items-center gap-2 rounded-lg border border-border bg-surface px-2 py-1.5 text-sm">
              <Link to={`${base}/${l.key}`} className="min-w-0 flex-1">
                <span className="block break-words font-medium">
                  {l.name}
                  {l.default && <span className="ml-2 text-xs font-normal text-accent">{t("obj.layout.default")}</span>}
                </span>
                <span className="block break-words text-xs text-muted">{summary(l) || t("obj.layout.when_none")}</span>
              </Link>
              {!readOnly && layouts.length > 1 && (
                <>
                  <button type="button" aria-label={t("obj.layout.up", { name: l.name })} title={t("obj.layout.up", { name: l.name })} disabled={i === 0} onClick={() => move(i, -1)} className={ICON_BTN}>
                    <ArrowUp size={14} aria-hidden />
                  </button>
                  <button type="button" aria-label={t("obj.layout.down", { name: l.name })} title={t("obj.layout.down", { name: l.name })} disabled={i === layouts.length - 1} onClick={() => move(i, 1)} className={ICON_BTN}>
                    <ArrowDown size={14} aria-hidden />
                  </button>
                </>
              )}
              <Editing><Link to={`${base}/${l.key}`} aria-label={t("obj.layout.edit", { name: l.name })} title={t("obj.layout.edit", { name: l.name })} className={ICON_BTN}>
                <Pencil size={14} aria-hidden />
              </Link></Editing>
              <Editing><button type="button" aria-label={t("obj.layout.remove", { name: l.name })} title={t("obj.layout.remove", { name: l.name })} onClick={() => setDeleting(l)} className={`${ICON_BTN} hover:text-danger`}>
                <Trash2 size={14} aria-hidden />
              </button></Editing>
            </li>
          ))}
        </ul>
      )}
      <ConfirmDialog
        open={!!deleting}
        onOpenChange={(o) => !o && setDeleting(null)}
        title={t("obj.layout.delete_title")}
        message={t("obj.layout.delete_confirm", { name: deleting?.name ?? "" })}
        confirmLabel={t("common.delete")}
        onConfirm={() => {
          void store(layouts.filter((l) => l.key !== deleting?.key));
          setDeleting(null);
        }}
      />
    </Card>
  );
}
