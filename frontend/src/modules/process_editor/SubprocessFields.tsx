// SPDX-License-Identifier: LicenseRef-ABPM
import { Trash2 } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Alert, Button, ChoiceField, InputField, Segmented, TextArea } from "@/modules/design_system";
import { allFields, type FormField } from "@/modules/forms";
import { AdvancedOnly } from "@/modules/shell";
import { api } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { SourceButton } from "./SourcePicker";
import type { ProcessDetail, ProcessSpec, ProcessSummary } from "./processApi";
import { firstAgent } from "./subprocessStart";

const ASK = "ask:";

export interface SubprocessDraft {
  processId: string;
  minutes: string;
  prompt: string;
  map: Record<string, string>;
  /** agent, który zaczyna wybrany podproces (do ustawienia bloczka w jego torze) */
  startAgentId?: string | null;
}

/** Jeden parametr podprocesu: źródło wartości albo opis, z którego AI zbuduje wartość. */
function ParamRow({ field, value, onChange }: { field: FormField; value: string; onChange: (v: string) => void }) {
  const t = useT();
  const byAi = value.startsWith(ASK);
  const name = `${field.label}${field.required ? " *" : ""}`;
  return (
    <li className="space-y-2 rounded-md border border-border bg-raised p-3">
      <div>
        <p className="text-sm font-medium">{name}</p>
        {field.help && <p className="text-xs text-muted">{field.help}</p>}
      </div>
      <Segmented<"source" | "ai">
        label={`${t("process.sub.param_mode")}: ${field.label}`}
        value={byAi ? "ai" : "source"}
        onChange={(m) => onChange(m === "ai" ? ASK : "")}
        options={[
          { value: "source", label: t("process.sub.param_source") },
          { value: "ai", label: t("process.sub.param_ai") },
        ]}
      />
      {byAi ? (
        <InputField label={`${t("process.sub.param_hint")}: ${field.label}`} value={value.slice(ASK.length)} onChange={(v) => onChange(`${ASK}${v}`)} placeholder={t("process.sub.param_hint_placeholder")} />
      ) : (
        <SourceButton label={field.label} value={value} onChange={onChange} />
      )}
    </li>
  );
}

/**
 * Podproces: wybór procesu (pomocnicze na górze), parametry i najdłuższy czas czekania.
 * Tryb prosty: polecenie, według którego AI buduje parametry. Zaawansowany: źródło albo opis przy każdym parametrze.
 */
export function SubprocessFields({ selfId, draft, setDraft }: { spec: ProcessSpec; selfId: string; stepId: string; draft: SubprocessDraft; setDraft: (d: SubprocessDraft) => void }) {
  const t = useT();
  const [items, setItems] = useState<ProcessSummary[] | null>(null);
  const [child, setChild] = useState<ProcessDetail | null>(null);
  useEffect(() => {
    api<{ items: ProcessSummary[] }>("/processes").then(
      (r) => setItems(r.items.filter((p) => p.id !== selfId)),
      () => setItems([]),
    );
  }, [selfId]);
  useEffect(() => {
    setChild(null);
    if (!draft.processId) return;
    api<ProcessDetail>(`/processes/${draft.processId}`).then(setChild, () => setChild(null));
  }, [draft.processId]);
  const startId = child ? (firstAgent(child)?.id ?? null) : undefined;
  useEffect(() => {
    if (startId !== undefined && startId !== draft.startAgentId) setDraft({ ...draft, startAgentId: startId });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [startId]);
  const choices = useMemo(() => {
    const helpers = (items ?? []).filter((p) => p.trigger_kind === "process");
    const rest = (items ?? []).filter((p) => p.trigger_kind !== "process");
    return [...helpers.map((p) => ({ value: p.id, label: p.name, detail: t("process.trigger.process") })), ...rest.map((p) => ({ value: p.id, label: p.name }))];
  }, [items, t]);
  const params = child?.spec.inputs ? allFields(child.spec.inputs).filter((f) => f.type !== "info") : [];
  const keys = new Set(params.map((f) => f.key));
  const stale = Object.keys(draft.map).filter((k) => !keys.has(k));
  const set = (patch: Partial<SubprocessDraft>) => setDraft({ ...draft, ...patch });
  return (
    <>
      <ChoiceField label={t("process.sub.process")} value={draft.processId || null} onChange={(processId) => set({ processId, map: {} })} choices={choices} />
      {items && items.length === 0 && <p className="text-sm text-muted">{t("process.sub.none")}</p>}
      {params.length > 0 && (
        <fieldset className="space-y-3">
          <legend className="mb-1 text-sm text-muted">{t("process.sub.params")}</legend>
          <TextArea label={t("process.sub.param_prompt")} value={draft.prompt} onChange={(prompt) => set({ prompt })} rows={2} placeholder={t("process.sub.param_prompt_placeholder")} />
          <AdvancedOnly>
            <ul aria-label={t("process.sub.params")} className="space-y-2">
              {params.map((f) => (
                <ParamRow key={f.key} field={f} value={draft.map[f.key] ?? ""} onChange={(v) => set({ map: { ...draft.map, [f.key]: v } })} />
              ))}
            </ul>
          </AdvancedOnly>
        </fieldset>
      )}
      {stale.length > 0 && child && (
        <Alert>
          <span className="flex flex-wrap items-center gap-2">
            {t("process.sub.params_changed", { names: stale.join(", ") })}
            <Button variant="ghost" onClick={() => set({ map: Object.fromEntries(Object.entries(draft.map).filter(([k]) => keys.has(k))) })}>
              <Trash2 size={14} aria-hidden />
              {t("process.sub.params_drop")}
            </Button>
          </span>
        </Alert>
      )}
      <InputField className="max-w-xs" type="number" label={t("process.sub.timeout")} value={draft.minutes} onChange={(minutes) => set({ minutes })} placeholder={t("process.sub.timeout_placeholder")} />
    </>
  );
}
