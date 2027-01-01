// SPDX-License-Identifier: LicenseRef-ABPM
import { Eye, Pencil } from "lucide-react";
import { useState } from "react";
import { Button } from "@/modules/design_system";
import type { Values } from "@/modules/forms";
import { displayValue, type ObjectField } from "@/modules/objects/ObjectsPage";
import type { ObjectSection } from "@/modules/objects/layout";
import { RecordFields } from "@/modules/objects/RecordFields";
import { useT } from "@/shared/i18n";

/** Dane elementu „Obiekt” w zadaniu manualnym (`prefill[klucz pola]`, buduje je silnik). */
export interface ObjectFormPayload {
  object_id: string;
  object: string;
  fields: ObjectField[];
  sections?: ObjectSection[] | null;
  save: boolean;
  editable?: boolean;
  records: { id: string; data: Record<string, unknown> }[];
  /** Ile rekordów pasuje, gdy zadanie pokazuje tylko część. */
  total?: number;
}

export type ObjectEdits = Record<string, Values>;

const same = (a: unknown, b: unknown) => JSON.stringify(a ?? "") === JSON.stringify(b ?? "") || String(a ?? "") === String(b ?? "");

/** Tylko zmienione pola każdego rekordu (do odpowiedzi zadania). */
export function changedOnly(payload: ObjectFormPayload, edits: ObjectEdits): Record<string, Values> {
  const out: Record<string, Values> = {};
  for (const r of payload.records) {
    const now = edits[r.id] ?? {};
    const diff = Object.fromEntries(Object.entries(now).filter(([k, v]) => !same(v, r.data[k])));
    if (Object.keys(diff).length) out[r.id] = diff;
  }
  return out;
}

export const initialEdits = (payload: ObjectFormPayload): ObjectEdits => Object.fromEntries(payload.records.map((r) => [r.id, { ...r.data } as Values]));

/**
 * Podgląd i poprawa danych obiektu przed dalszą pracą: jeden rekord jako formularz rekordu, wiele jako tabela
 * z edycją w wierszu (te same kontrolki co w Danych obiektu, z polem Plik i Odwołanie).
 */
export function ObjectFormTask({ payload, title, edits, onChange }: { payload: ObjectFormPayload; title?: string; edits: ObjectEdits; onChange: (e: ObjectEdits) => void }) {
  const t = useT();
  const [open, setOpen] = useState<string | null>(null);
  const fields = payload.fields;
  const shown = fields.filter((f) => f.type !== "file").slice(0, 4);
  const set = (id: string, v: Values) => onChange({ ...edits, [id]: v });
  const changed = changedOnly(payload, edits);
  const readOnly = payload.editable === false;
  const heading = title || t("task.object.title", { name: payload.object });
  return (
    <section aria-label={heading} className="space-y-3 rounded-lg border border-border p-3">
      <header className="space-y-0.5">
        <h3 className="text-sm font-semibold">{heading}</h3>
        {!readOnly && <p className="text-xs text-muted">{t(payload.save ? "task.object.saves" : "task.object.run_only")}</p>}
      </header>
      {(payload.total ?? 0) > payload.records.length && (
        <p role="status" className="text-xs text-warning">
          {t("task.object.partial", { shown: payload.records.length, total: payload.total! })}
        </p>
      )}
      {payload.records.length === 0 && <p className="text-sm text-muted">{t("task.object.empty")}</p>}
      {payload.records.length === 1 && <RecordFields fields={fields} sections={payload.sections} readOnly={readOnly} values={edits[payload.records[0]!.id] ?? {}} original={payload.records[0]!.data as Values} onChange={(v) => set(payload.records[0]!.id, v)} label={payload.object} />}
      {payload.records.length > 1 && (
        <ul aria-label={t("task.object.records")} className="divide-y divide-border rounded-md border border-border">
          {payload.records.map((r, i) => {
            const name = String(edits[r.id]?.[shown[0]?.key ?? ""] ?? r.data[shown[0]?.key ?? ""] ?? `${i + 1}`);
            return (
              <li key={r.id} className="p-2">
                <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm">
                  {shown.map((f) => (
                    <span key={f.key} className="min-w-0 break-words">
                      <span className="text-xs text-muted">{f.label}: </span>
                      {displayValue(f, edits[r.id]?.[f.key] ?? r.data[f.key])}
                    </span>
                  ))}
                  {changed[r.id] && <span className="rounded bg-warning/15 px-1.5 text-xs text-warning">{t("task.object.changed")}</span>}
                  <span className="flex-1" />
                  <Button variant="ghost" aria-expanded={open === r.id} aria-label={t(readOnly ? "task.object.show" : "task.object.edit", { name })} onClick={() => setOpen(open === r.id ? null : r.id)}>
                    {readOnly ? <Eye size={14} aria-hidden /> : <Pencil size={14} aria-hidden />}
                  </Button>
                </div>
                {open === r.id && (
                  <div className="mt-2 space-y-3 rounded-md bg-raised p-3">
                    <RecordFields fields={fields} sections={payload.sections} readOnly={readOnly} values={edits[r.id] ?? {}} original={r.data as Values} onChange={(v) => set(r.id, v)} label={name} />
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
