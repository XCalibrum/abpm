// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useState, type ReactNode } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { FileText, Sparkles, Trash2 } from "lucide-react";
import { Alert, Button, Card, ChoiceField, ConfirmDialog, InfoTip, LinkButton, Page, RichTextField, Switch } from "@/modules/design_system";
import { TemplatePicker, type Template } from "@/modules/form_library";
import { allFields, cleanForm, FormBuilder, formOf, isInput, problems, setReadOnly, type Form } from "@/modules/forms";
import { useAccess } from "@/modules/shell";
import type { AgentSummary } from "@/modules/agents/agentsApi";
import { PresenceMark } from "@/modules/presence";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { ObjectElementPreview, ObjectElementSettings } from "./ObjectElement";
import { AssigneesField } from "./AssigneesField";
import { NO_ASSIGNEES, removeStep, setAssistant, updateStep, type Assignees, type ProcessDetail, type Step } from "./processApi";
import { PublishFields, applyPublishDraft, publishDraftOf } from "./PublishFields";
import { SourceScopeProvider, useFormSourcePicker } from "./SourcePicker";
import { StepKindHeader } from "./StepFormPage";
import { SyncNotice } from "./SyncNotice";
import { useProcess } from "./useProcess";
import { useTouched } from "./useTouched";

/** Dokłada sekcje drugiego formularza, bez pól, które krok już ma (ten sam klucz i rodzaj). */
function appendSections(form: Form, extra: Form): Form {
  const own = new Map(allFields(form).map((f) => [f.key, f.type]));
  const sections = extra.sections.flatMap((section) => {
    const fields = section.fields
      .filter((f) => own.get(f.key) !== f.type)
      .map((f) => {
        let key = f.key;
        for (let n = 2; own.has(key); n += 1) key = `${f.key}_${n}`;
        own.set(key, f.type);
        return { ...f, key };
      });
    return fields.length ? [{ ...section, fields }] : [];
  });
  return { ...form, sections: [...form.sections, ...sections] };
}

function Builder({ process, step, save, saveErrors, notice, touch }: { process: ProcessDetail; step: Step; save: ReturnType<typeof useProcess>["save"]; saveErrors: string[]; notice: ReactNode; touch: ReturnType<typeof useTouched>["props"] }) {
  const sourcePicker = useFormSourcePicker();
  const t = useT();
  const navigate = useNavigate();
  const { allows } = useAccess();
  const back = `/processes/${process.id}`;
  const [form, setForm] = useState<Form>(() => formOf(step.form));
  // ustawienia kroku są nad formularzem: kliknięcie kroku na kanwie otwiera od razu formularz
  const [title, setTitle] = useState(step.title);
  const [instructions, setInstructions] = useState(step.instructions);
  const [allowReject, setAllowReject] = useState(step.allow_reject !== false);
  const [assignees, setAssignees] = useState<Assignees>({ ...NO_ASSIGNEES, ...step.assignees });
  const [ack, setAck] = useState(!!step.ack);
  const [notify, setNotify] = useState(!!step.notify);
  const [publishDraft, setPublishDraft] = useState(() => publishDraftOf(step));
  const [deleting, setDeleting] = useState(false);
  const pool = process.spec.pools.find((p) => p.id === step.pool);
  const [assistant, setAssistantId] = useState(pool && !pool.system ? (pool.agent_id ?? "") : "");
  const [agents, setAgents] = useState<AgentSummary[]>([]);
  const manual = step.kind === "manual";
  useEffect(() => {
    if (manual) api<{ items: AgentSummary[] }>("/agents").then((r) => setAgents(r.items), () => undefined);
  }, [manual]);
  const [busy, setBusy] = useState(false);
  const [suggesting, setSuggesting] = useState(false);
  const [suggestError, setSuggestError] = useState<string | null>(null);
  const [library, setLibrary] = useState(false);
  const found = manual && ack ? [] : problems(form);
  const peopleParams = allFields(formOf(process.spec.inputs)).filter((f) => f.type === "user" || f.type === "group").map((f) => ({ key: f.key, label: f.label }));
  // odrzucenie można wyłączyć tylko w widoku tylko do odczytu
  const canReject = !form.read_only || allowReject;

  /** AI proponuje widok wyniku z kroków procesu; człowiek poprawia go w kreatorze i zapisuje. */
  const suggest = async () => {
    setSuggesting(true);
    setSuggestError(null);
    try {
      const r = await api<{ form: Form }>("/process-runs/suggest-form", { method: "POST", body: { process: process.spec, step_id: step.id } });
      setForm(formOf(r.form));
    } catch (e) {
      setSuggestError(humanMessage(e));
    } finally {
      setSuggesting(false);
    }
  };

  /** Pola z biblioteki dochodzą jako kolejne sekcje (kopia, bez powiązania z szablonem). */
  const insert = async (templateId: string) => {
    setLibrary(false);
    setSuggestError(null);
    try {
      const { form: picked } = await api<Template>(`/form-templates/${templateId}`);
      setForm((current) => (allFields(current).length === 0 ? formOf(picked) : appendSections(current, formOf(picked))));
    } catch (e) {
      setSuggestError(humanMessage(e));
    }
  };

  const remove = async () => {
    if (await save((fresh) => removeStep(fresh, step.id))) navigate(back, { replace: true });
    setDeleting(false);
  };

  const submit = async () => {
    setBusy(true);
    const savedKeys = new Set(allFields(formOf(step.form)).map((f) => f.key));
    const base: Step = {
      ...step,
      title: title.trim() || t(`process.kind.${step.kind}`),
      form: manual && ack ? { ...form, sections: [] } : cleanForm(form, savedKeys),
      ...(manual ? { ack } : {}),
      ...(manual || step.kind === "review" ? { notify } : {}),
      ...(step.kind === "manual" ? { instructions } : {}),
      ...(step.kind === "review" ? { allow_reject: canReject } : {}),
      ...(manual || step.kind === "review" ? { assignees: assignees.user_ids.length || assignees.group_ids.length || assignees.sources?.length ? assignees : NO_ASSIGNEES } : {}),
    };
    const next = step.kind === "publish" ? applyPublishDraft(base, publishDraft) : base;
    const moved = manual && assistant !== (pool && !pool.system ? (pool.agent_id ?? "") : "");
    const saved = await save((fresh) => {
      if (!fresh.steps.some((s) => s.id === step.id)) return null;
      // bez możliwości odrzucenia nie ma drogi „gdy odrzucone”
      const spec = step.kind === "review" && !canReject ? { ...fresh, edges: fresh.edges.filter((e) => !(e.source === step.id && e.kind === "rework")) } : fresh;
      const updated = updateStep(spec, next);
      return moved ? setAssistant(updated, step.id, assistant || null) : updated;
    });
    setBusy(false);
    if (saved) navigate(back, { replace: true });
  };

  return (
    <Page
      className="max-w-none"
      title={step.title}
      crumbs={[
        { label: t("nav.processes"), to: "/processes" },
        { label: process.name, to: back },
      ]}
      actions={
        <>
          <PresenceMark kind="process" id={process.id} />
          {step.kind === "review" && (
            <Button busy={suggesting} onClick={() => void suggest()}>
              <Sparkles size={14} aria-hidden />
              {t("process.form.suggest")}
            </Button>
          )}
          {manual && !ack && allows("form.use") && (
            <Button onClick={() => setLibrary(true)}>
              <FileText size={14} aria-hidden />
              {t("forms_lib.from_library")}
            </Button>
          )}
          <Button variant="ghost" aria-label={t("process.step.delete")} onClick={() => setDeleting(true)}>
            <Trash2 size={14} aria-hidden />
          </Button>
          <LinkButton to={back} replace variant="ghost">
            {t("common.cancel")}
          </LinkButton>
          <Button variant="primary" busy={busy} disabled={found.length > 0} onClick={() => void submit()}>
            {t("common.save")}
          </Button>
        </>
      }
    >
      {saveErrors.length > 0 && <Alert>{saveErrors.join(" ")}</Alert>}
      {notice}
      <div className="space-y-4" {...touch}>
      {suggestError && <Alert>{suggestError}</Alert>}
      <Card>
        <StepKindHeader kind={step.kind} title={title} setTitle={setTitle} />
        {step.kind === "manual" && <RichTextField label={t(ack ? "task.ack_body" : "process.instructions.manual")} value={instructions} onChange={setInstructions} placeholder={t("process.instructions.manual_placeholder")} minRows={2} />}
        {manual && (
          <div className="flex items-center gap-1">
            <Switch checked={ack} onChange={setAck} label={t("task.ack")} />
            <InfoTip text={t("task.ack_hint")} />
          </div>
        )}
        {(manual || step.kind === "review") && (
          <div className="flex items-center gap-1">
            <Switch checked={notify} onChange={setNotify} label={t("task.notify")} />
            <InfoTip text={t("task.notify_hint")} />
          </div>
        )}
        {manual && !ack && (
          <div className="space-y-1">
            <p className="text-sm text-muted">{t("process.assistant")}</p>
            <ChoiceField modal label={t("process.assistant")} value={assistant} onChange={setAssistantId} choices={[{ value: "", label: t("process.assistant.none") }, ...agents.map((a) => ({ value: a.id, label: a.name, detail: a.role }))]} />
            <p className="text-xs text-muted">{t("process.assistant.hint")}</p>
          </div>
        )}
        {(step.kind === "review" || step.kind === "publish") && (
          <div className="space-y-2">
            <div>
              <Switch checked={!!form.read_only} onChange={(on) => setForm(setReadOnly(form, on))} label={t("form.read_only")} />
              <p className="pl-11 text-xs text-muted">{t("form.read_only_hint")}</p>
            </div>
            {step.kind === "review" && form.read_only && (
              <div className="pl-11">
                <Switch checked={allowReject} onChange={setAllowReject} label={t("process.step.allow_reject")} />
                <span className="block pl-11 text-xs text-muted">{t("process.step.allow_reject_hint")}</span>
              </div>
            )}
          </div>
        )}
      </Card>
      {(manual || step.kind === "review") && (
        <Card>
          <AssigneesField value={assignees} onChange={setAssignees} params={peopleParams} canSplit={manual} />
        </Card>
      )}
      {step.kind === "publish" && <PublishFields spec={process.spec} step={step} draft={publishDraft} setDraft={setPublishDraft} />}
      {!(manual && ack) && <FormBuilder translateScope={`process:${process.id}:step:${step.id}`} form={form} onChange={setForm} object={step.kind === "manual" ? { settings: (field, patch) => <ObjectElementSettings spec={process.spec} field={field} onChange={patch} />, preview: (field) => <ObjectElementPreview field={field} /> } : undefined} review={{ processId: process.id, sourcePicker, steps: process.spec.steps.filter((s) => s.id !== step.id && s.kind !== "end").map((s) => ({ id: s.id, title: s.title, ...(s.kind === "manual" || s.kind === "review" ? { fields: (s.form?.sections ?? []).flatMap((sec) => sec.fields).filter(isInput).map((x) => ({ key: x.key, label: x.label })) } : {}) })) }} />}
      </div>
      <TemplatePicker open={library} onOpenChange={setLibrary} onPick={(item) => void insert(item.id)} />
      <ConfirmDialog open={deleting} onOpenChange={setDeleting} title={t("process.step.delete_title")} message={t("process.step.delete_confirm", { name: step.title })} confirmLabel={t("common.delete")} onConfirm={remove} />
    </Page>
  );
}

/** Kreator formularza zadania manualnego `/processes/:processId/steps/:stepId/form`. */
export function StepFormBuilderPage() {
  const t = useT();
  const { processId = "", stepId = "" } = useParams();
  const touched = useTouched();
  const navigate = useNavigate();
  const { process, error, saveErrors, save, conflict, stale, epoch, load, overwrite } = useProcess(processId, { dirty: touched.dirty });
  if (!process) return error ? <Alert>{error}</Alert> : null;
  const step = process.spec.steps.find((s) => s.id === stepId);
  if (!step || (step.kind !== "manual" && step.kind !== "review" && step.kind !== "publish")) return <Alert>{t("errors.not_found")}</Alert>;
  return (
    <SourceScopeProvider value={{ process, stepId: step.id, crumbs: [process.name, step.title] }}>
      <Builder
        key={`${step.id}:${epoch}`}
        process={process}
        step={step}
        save={save}
        saveErrors={saveErrors}
        touch={touched.props}
        notice={
          <SyncNotice
            conflict={conflict}
            stale={stale}
            onLoad={() => {
              touched.reset();
              void load();
            }}
            onOverwrite={() => void overwrite().then((saved) => saved && navigate(`/processes/${process.id}`, { replace: true }))}
          />
        }
      />
    </SourceScopeProvider>
  );
}
