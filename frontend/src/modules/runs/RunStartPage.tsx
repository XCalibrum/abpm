// SPDX-License-Identifier: LicenseRef-ABPM
import { formFields } from "@/modules/forms/assistantFields";
import { textField, useAssistantForm } from "@/shared/assistantForm";
import { useEffect, useState } from "react";
import { useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { Alert, ChoiceField, FormPage, PickerChoiceField, RichTextField } from "@/modules/design_system";
import { FormFill, type RecordRef, type Values, RecordChips } from "@/modules/forms";
import type { ConversationDetail } from "@/modules/chat/chatApi";
import { conversationFiles, transcript } from "@/modules/chat/processStart";
import { startableProcessSource, type ProcessDetail } from "@/modules/process_editor/processApi";
import { useCurrentUser } from "@/modules/shell";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import type { RunDetail } from "./runsApi";
import { chatAgent, inputsForm, runPath, startValues } from "./startForm";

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
 * Uruchomienie procesu `/runs/new`: od razu to, co wynika ze startu procesu. „Z rozmowy” otwiera czat z agentem procesu
 * (`?process=`), „Z formularza” i „Z obiektu” pokazują parametry (z rekordem i plikami). Z rozmowy (`?conversation=`,
 * gdy brakuje parametrów `&form=1`) i z wiedzy przebiegu (`?from_run=`) dane wejściowe idą same, bez przepisywania.
 */
export function RunStartPage() {
  const t = useT();
  const navigate = useNavigate();
  const { can } = useCurrentUser();
  const [params] = useSearchParams();
  // z czatu: niewysłany tekst i wybrane rekordy
  const carried = (useLocation().state ?? {}) as { records?: RecordRef[]; input?: string };
  const conversation = params.get("conversation");
  const fromRun = params.get("from_run");
  const forceForm = params.get("form") === "1";
  // proces wskazany z góry (przycisk „Uruchom” przy procesie): uruchamiamy właśnie ten, bez listy innych
  const fixed = params.get("process");
  // rekord wybrany z góry (play przy rekordzie): parametr i id rekordu
  const inputKey = params.get("input_key");
  const record = params.get("record");
  const [base, setBase] = useState<RunDetail | null>(null);
  const [extra, setExtra] = useState("");
  const [processId, setProcessId] = useState<string | null>(fixed);
  const [chosen, setChosen] = useState<ProcessDetail | null>(null);
  const [talk, setTalk] = useState<ConversationDetail | null>(null);
  const [description, setDescription] = useState("");
  const [values, setValues] = useState<Values>({});
  const [errors, setErrors] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [records, setRecords] = useState<RecordRef[]>(carried.records ?? []);
  const [stopAt, setStopAt] = useState<string | null>(null);

  useEffect(() => {
    setChosen(null);
    setStopAt(null);
    if (!processId) return;
    api<ProcessDetail>(`/processes/${processId}`).then(
      (p) => {
        setChosen(p);
        setValues({ ...startValues(p), ...(inputKey && record ? { [inputKey]: record } : {}) });
      },
      (e: unknown) => setErrors([humanMessage(e)]),
    );
  }, [processId, inputKey, record]);

  const kind = chosen ? (chosen.spec.trigger?.kind ?? "manual") : null;
  const fresh = !conversation && !fromRun && !record && !forceForm;
  const agent = chosen && kind === "manual" && fresh && can("agent.run") && chosen.ready && chosen.published_version !== null ? chatAgent(chosen) : null;
  useEffect(() => {
    if (agent) navigate(`/agents/${agent}/chat?process=${processId}`, { replace: true });
  }, [agent, processId, navigate]);

  useEffect(() => {
    if (!conversation) return;
    api<ConversationDetail>(`/conversations/${conversation}`).then(setTalk, (e: unknown) => setErrors([humanMessage(e)]));
  }, [conversation]);
  useEffect(() => {
    if (!fromRun) return;
    api<RunDetail>(`/process-runs/${fromRun}`).then(setBase, (e: unknown) => setErrors([humanMessage(e)]));
  }, [fromRun]);

  const form = chosen && kind !== "event" ? inputsForm(chosen) : undefined;
  // bez czatu (brak agenta albo uprawnień) to jedyne miejsce na opis zlecenia
  const describe = !!chosen && kind === "manual" && !conversation && !fromRun && !record && !agent;

  const submit = async () => {
    if (!processId) return setErrors([t("run.pick_process")]);
    if (kind === "event") return setErrors([t("run.event_only")]);
    setBusy(true);
    try {
      const input = [talk ? transcript(talk, t("run.you"), t("run.agent")) : "", carried.input ?? "", base ? knowledge(base, (k) => t(`run.knowledge.${k}`)) : "", extra.trim() ? `---\n\n${extra.trim()}` : "", describe ? description.trim() : ""].filter(Boolean).join("\n\n");
      const files = talk ? await conversationFiles(talk) : [];
      const run = await api<RunDetail>("/process-runs", { method: "POST", body: { process_id: processId, source: conversation ? "chat" : "manual", values: form ? values : {}, ...(records.length ? { records: records.map(({ object_id, record_id }) => ({ object_id, record_id })) } : {}), ...(files.length ? { files } : {}), ...(stopAt ? { stop_at: stopAt } : {}), input } });
      navigate(stopAt ? `/runs/${run.id}` : runPath(chosen, run.id), { replace: true });
    } catch (e) {
      setErrors([humanMessage(e)]);
    } finally {
      setBusy(false);
    }
  };

  useAssistantForm(
    agent
      ? null
      : {
          fields: [
            ...(form ? formFields(form, values, setValues) : []),
            describe && textField("description", t("run.describe"), description, setDescription),
            !!base && textField("continue_prompt", t("run.continue_prompt"), extra, setExtra),
          ],
        },
  );
  if (agent) return null;
  return (
    <FormPage title={fixed && chosen ? t("run.start_named", { name: chosen.name }) : t("run.start")} crumbs={[{ label: t("nav.runs"), to: "/runs" }]} cancelTo="/runs" onSubmit={submit} submitLabel={t("run.start_submit")} busy={busy} errors={errors}>
      {fixed && chosen && (!chosen.ready || chosen.published_version === null) && <Alert>{t("process.run_blocked")}</Alert>}
      {fixed && chosen?.description && <p className="text-sm text-muted">{chosen.description}</p>}
      {kind === "event" && <Alert>{t("run.event_only")}</Alert>}
      {!fixed && <PickerChoiceField modalOnly label={t("run.process")} noneLabel={t("run.pick_process")} source={startableProcessSource} value={processId} currentLabel={chosen?.id === processId ? chosen?.name : undefined} onChange={setProcessId} empty={<Alert>{t("run.no_ready_process")}</Alert>} />}
      {base && <Alert>{t("run.continue_from", { name: base.name })}</Alert>}
      {form && <FormFill form={form} translateScope={`process:${processId}:in`} values={values} onChange={setValues} label={t("run.inputs")} />}
      {base && <RichTextField label={t("run.continue_prompt")} value={extra} onChange={setExtra} minRows={4} placeholder={t("run.continue_prompt_placeholder")} />}
      {describe && <RichTextField label={t("run.describe")} value={description} onChange={setDescription} minRows={6} />}
      {chosen && kind !== "event" && (chosen.spec.steps?.length ?? 0) > 1 && (
        <ChoiceField modal label={t("run.stop_before")} buttonLabel={t("run.stop_never")} value={stopAt} onChange={(v) => setStopAt(v || null)} choices={[{ value: "", label: t("run.stop_never") }, ...chosen.spec.steps.filter((s) => s.id !== chosen.spec.start).map((s) => ({ value: s.id, label: s.title }))]} />
      )}
      {records.length > 0 && <RecordChips items={records} onRemove={(i) => setRecords((all) => all.filter((_, j) => j !== i))} />}
    </FormPage>
  );
}
