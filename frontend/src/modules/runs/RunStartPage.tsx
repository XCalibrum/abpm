// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { Database } from "lucide-react";
import { Alert, Button, ChoiceList, FormPage, InputField, RichTextField } from "@/modules/design_system";
import { FormFill, initialValues, RecordAttachDialog, RecordChips, type RecordRef, type Values } from "@/modules/forms";
import type { ConversationDetail } from "@/modules/chat/chatApi";
import type { ProcessDetail, ProcessSummary } from "@/modules/process_editor/processApi";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import type { RunDetail } from "./runsApi";

/** Parametry wyzwalacza jako wartości formularza: obiekty (np. powiązanie ze zdarzeniem `{event}`) dają pole puste, nie „[object Object]”. */
function scalarParams(params: Record<string, unknown> | undefined): Values {
  const out: Values = {};
  for (const [k, v] of Object.entries(params ?? {})) {
    if (v !== null && typeof v === "object" && !Array.isArray(v)) continue;
    out[k] = v;
  }
  return out;
}

/** Rozmowa jako dane wejściowe procesu: pytania człowieka i odpowiedzi agenta po kolei. */
export function transcript(conv: ConversationDetail, you: string, agent: string): string {
  return conv.messages
    .flatMap((m) => [`**${you}:** ${m.prompt}`, m.result_text ? `**${agent}:** ${m.result_text}` : ""])
    .filter(Boolean)
    .join("\n\n");
}

/** Wiedza z zakończonego przebiegu (dane wejściowe, wyniki kroków, wynik końcowy) jako wejście kolejnego procesu. */
export function knowledge(run: RunDetail, label: (k: "input" | "result" | "steps" | "error") => string): string {
  const parts: string[] = [];
  if (run.input) parts.push(`## ${label("input")}\n\n${run.input}`);
  const steps = run.steps.filter((s) => s.output).map((s) => `### ${s.title}\n\n${s.output}`);
  if (steps.length) parts.push(`## ${label("steps")}\n\n${steps.join("\n\n")}`);
  if (run.result) parts.push(`## ${label("result")}\n\n${run.result}`);
  if (run.error) parts.push(`## ${label("error")}\n\n${run.error}`);
  return `# ${run.name}\n\n${parts.join("\n\n")}`;
}

/**
 * Uruchomienie procesu `/runs/new`: wybór procesu (gotowego) i dane wejściowe — wpisane albo z rozmowy w czacie
 * (`?conversation=`) albo z wiedzy zakończonego przebiegu (`?from_run=`, plus dodatkowy prompt); `?process=` wybiera proces z góry (przycisk „Uruchom” w edytorze).
 */
export function RunStartPage() {
  const t = useT();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const conversation = params.get("conversation");
  const fromRun = params.get("from_run");
  const [base, setBase] = useState<RunDetail | null>(null);
  const [extra, setExtra] = useState("");
  const [summary, setSummary] = useState("");
  const [processes, setProcesses] = useState<ProcessSummary[] | null>(null);
  const [processId, setProcessId] = useState<string | null>(params.get("process"));
  // proces wskazany z góry (przycisk „Uruchom” przy procesie): uruchamiamy właśnie ten, bez listy innych
  const fixed = params.get("process");
  const [chosen, setChosen] = useState<ProcessDetail | null>(null);
  const [input, setInput] = useState("");
  const [inputsForm, setInputsForm] = useState<ProcessDetail["spec"]["inputs"]>(undefined);
  const [values, setValues] = useState<Values>({});
  const [errors, setErrors] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [records, setRecords] = useState<RecordRef[]>([]);
  const [attaching, setAttaching] = useState(false);
  // rekord wybrany z góry (play przy rekordzie): parametr i id rekordu
  const inputKey = params.get("input_key");
  const record = params.get("record");

  useEffect(() => {
    api<{ items: ProcessSummary[] }>("/processes").then(
      (r) => setProcesses(r.items.filter((p) => p.ready && p.published_version !== null && p.trigger_kind !== "process")),
      (e: unknown) => setErrors([humanMessage(e)]),
    );
  }, []);
  // proces z parametrami wejściowymi: formularz do wypełnienia przed startem
  useEffect(() => {
    setInputsForm(undefined);
    if (!processId) return;
    api<ProcessDetail>(`/processes/${processId}`).then(
      (p) => {
        setChosen(p);
        const form = p.spec.inputs;
        const has = !!form && form.sections.some((s) => s.fields.length > 0);
        setInputsForm(has ? form : undefined);
        setValues(has && form ? { ...initialValues(form), ...scalarParams(p.spec.trigger?.params), ...(inputKey && record ? { [inputKey]: record } : {}) } : {});
      },
      (e: unknown) => fixed && setErrors([humanMessage(e)]),
    );
  }, [processId, fixed, inputKey, record]);
  useEffect(() => {
    if (!conversation) return;
    api<ConversationDetail>(`/conversations/${conversation}`).then(
      (c) => setInput(transcript(c, t("run.you"), t("run.agent"))),
      () => undefined,
    );
  }, [conversation, t]);

  useEffect(() => {
    if (!fromRun) return;
    api<RunDetail>(`/process-runs/${fromRun}`).then(
      (r) => {
        setBase(r);
        setInput(knowledge(r, (k) => t(`run.knowledge.${k}`)));
      },
      (e: unknown) => setErrors([humanMessage(e)]),
    );
  }, [fromRun, t]);

  const submit = async () => {
    if (!processId) return setErrors([t("run.pick_process")]);
    setBusy(true);
    try {
      const run = await api<RunDetail>("/process-runs", { method: "POST", body: { process_id: processId, source: conversation ? "chat" : "manual", summary: summary.trim(), values: inputsForm ? values : {}, ...(records.length ? { records: records.map(({ object_id, record_id }) => ({ object_id, record_id })) } : {}), input: extra.trim() ? `${input}\n\n---\n\n${extra.trim()}` : input } });
      // proces z zadaniami dla człowieka: od razu tryb procesu w Moich zadaniach (ośmiornica czeka na pierwsze zadanie)
      const human = chosen?.id === processId && chosen.spec.steps.some((s) => s.kind === "manual" || s.kind === "review");
      navigate(human ? `/tasks?run=${run.id}` : `/runs/${run.id}`, { replace: true });
    } catch (e) {
      setErrors([humanMessage(e)]);
    } finally {
      setBusy(false);
    }
  };

  return (
    <FormPage title={fixed && chosen ? t("run.start_named", { name: chosen.name }) : t("run.start")} crumbs={[{ label: t("nav.runs"), to: "/runs" }]} cancelTo="/runs" onSubmit={submit} submitLabel={t("run.start_submit")} busy={busy} errors={errors}>
      {fixed && chosen && (!chosen.ready || chosen.published_version === null) && <Alert>{t("process.run_blocked")}</Alert>}
      {fixed && chosen?.description && <p className="text-sm text-muted">{chosen.description}</p>}
      {!fixed && processes && processes.length === 0 && <Alert>{t("run.no_ready_process")}</Alert>}
      {!fixed && processes && processes.length > 0 && <ChoiceList label={t("run.process")} value={processId} onChange={setProcessId} choices={processes.map((p) => ({ value: p.id, label: p.name, detail: p.description || undefined }))} />}
      {inputsForm && <FormFill form={inputsForm} translateScope={`process:${processId}:in`} values={values} onChange={setValues} label={t("run.inputs")} />}
      {base && <Alert>{t("run.continue_from", { name: base.name })}</Alert>}
      <InputField label={t("run.summary")} value={summary} onChange={setSummary} placeholder={t("run.summary_placeholder")} />
      {base && <RichTextField label={t("run.continue_prompt")} value={extra} onChange={setExtra} minRows={4} placeholder={t("run.continue_prompt_placeholder")} />}
      <RichTextField label={t("run.input_label")} value={input} onChange={setInput} minRows={8} placeholder={t("run.input_placeholder")} />
      <div className="flex flex-wrap items-center gap-2">
        <Button onClick={() => setAttaching(true)}>
          <Database size={14} aria-hidden />
          {t("record.attach")}
        </Button>
        <RecordChips items={records} onRemove={(i) => setRecords((all) => all.filter((_, j) => j !== i))} />
      </div>
      {attaching && <RecordAttachDialog onClose={() => setAttaching(false)} onPick={(ref) => setRecords((all) => (all.some((x) => x.record_id === ref.record_id) ? all : [...all, ref]))} />}
    </FormPage>
  );
}
