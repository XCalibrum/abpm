// SPDX-License-Identifier: LicenseRef-ABPM
import { Plus, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { Button, Card, ChoiceList, PickerChoiceField, Segmented, Switch } from "@/modules/design_system";
import { useAdvancedView } from "@/modules/shell";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { OBJECT_SOURCE, type ObjectField, type ObjectItem } from "./ObjectStepFields";
import { SourceButton } from "./SourcePicker";
import type { ProcessSpec, Step } from "./processApi";

/**
 * Ustawienia kroku „Publikuj wynik”, które nie są formularzem: nowy wynik albo aktualizacja wcześniejszego (wyszukanie
 * po rekordzie) i wartości do szukania. Status ustawia się jak każde pole formularza (pole typu „Status”).
 */
export interface PublishDraft {
  update: boolean;
  missing: "create" | "error";
  object_id: string;
  record_key: string;
  result_subject: string;
  result_search: string[];
}

/** Stary zapis bez `result_update`: ustawiony klucz rekordu = aktualizacja włączona (tak samo wczytuje serwer). */
export const publishDraftOf = (s: Step): PublishDraft => ({
  update: s.result_update ?? !!s.result_subject,
  missing: s.result_missing ?? "create",
  object_id: s.object_id ?? "",
  record_key: s.record_key ?? "",
  result_subject: s.result_subject ?? "",
  result_search: s.result_search ?? [],
});

export function applyPublishDraft(step: Step, d: PublishDraft): Step {
  const linked = d.update && !!d.object_id;
  return {
    ...step,
    result_update: d.update,
    result_missing: d.missing,
    object_id: linked ? d.object_id : null,
    record_key: linked ? d.record_key : "",
    result_subject: linked ? d.result_subject : "",
    result_search: d.result_search.filter(Boolean),
  };
}

export function PublishFields({ draft, setDraft }: { spec: ProcessSpec; step: Step; draft: PublishDraft; setDraft: (d: PublishDraft) => void }) {
  const t = useT();
  const [objectName, setObjectName] = useState<string | undefined>();
  const [fields, setFields] = useState<ObjectField[]>([]);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (!draft.object_id) {
      setFields([]);
      return;
    }
    api<ObjectItem>(`/objects/${draft.object_id}`).then(
      (o) => {
        setFields(o.fields ?? []);
        setObjectName(o.name);
      },
      (e: unknown) => setError(humanMessage(e)),
    );
  }, [draft.object_id]);
  const set = (change: Partial<PublishDraft>) => setDraft({ ...draft, ...change });
  const { advanced } = useAdvancedView();
  const filled = draft.result_search.filter(Boolean).length;
  const keyField = fields.find((f) => f.key === draft.record_key);
  return (
    <div className="space-y-4">
      <Card title={t("publish.sec.record")} collapseKey="step.publish.link" summary={draft.update ? t("publish.update_sum", { name: objectName ?? t("obj.step.sum.no_object") }) : t("publish.create_sum")}>
        {error && <p className="text-sm text-danger">{error}</p>}
        <Switch checked={draft.update} onChange={(update) => set({ update })} label={t("publish.update")} />
        {draft.update && (
          <div className="space-y-3 border-l-2 border-accent/40 pl-3">
            <p className="text-xs text-muted">{t("publish.update_hint", { object: objectName ?? "…", field: keyField?.label ?? "…" })}</p>
            <PickerChoiceField label={t("publish.object")} source={OBJECT_SOURCE} value={draft.object_id || null} currentLabel={objectName} onChange={(v) => set({ object_id: v === draft.object_id ? "" : v, record_key: "", result_subject: "" })} />
            {draft.object_id && (
              <>
                <ChoiceList label={t("publish.key")} value={draft.record_key || null} onChange={(v) => set({ record_key: v })} choices={fields.filter((f) => f.unique).map((f) => ({ value: f.key, label: f.label, ...(advanced ? { detail: <span className="font-mono">{f.key}</span> } : {}) }))} />
                <div className="space-y-1">
                  <p className="text-sm text-muted">{t("publish.subject")}</p>
                  <SourceButton label={t("publish.subject")} value={draft.result_subject} onChange={(v) => set({ result_subject: v })} />
                </div>
              </>
            )}
            <div className="space-y-1">
              <p className="text-sm text-muted">{t("publish.missing")}</p>
              <Segmented label={t("publish.missing")} value={draft.missing} onChange={(missing) => set({ missing })} options={[{ value: "create", label: t("publish.missing.create") }, { value: "error", label: t("publish.missing.error") }]} />
            </div>
          </div>
        )}
      </Card>
      <Card title={t("publish.sec.search")} collapseKey="step.publish.search" info={t("publish.search_hint")} summary={t("publish.search_sum", { n: filled })}>
        {draft.result_search.map((expr, i) => (
          <div key={i} className="flex items-center gap-2">
            <div className="min-w-0 flex-1">
              <SourceButton label={`${t("publish.search")} ${i + 1}`} value={expr} onChange={(v) => set({ result_search: draft.result_search.map((x, j) => (j === i ? v : x)) })} />
            </div>
            <Button variant="ghost" aria-label={`${t("common.delete")} ${i + 1}`} onClick={() => set({ result_search: draft.result_search.filter((_, j) => j !== i) })}>
              <Trash2 size={14} aria-hidden />
            </Button>
          </div>
        ))}
        {draft.result_search.length < 6 && (
          <Button onClick={() => set({ result_search: [...draft.result_search, ""] })}>
            <Plus size={14} aria-hidden />
            {t("publish.search_add")}
          </Button>
        )}
      </Card>
    </div>
  );
}
