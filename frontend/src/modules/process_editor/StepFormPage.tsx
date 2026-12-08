// SPDX-License-Identifier: LicenseRef-ABPM
import { Trash2 } from "lucide-react";
import { useState } from "react";
import { Navigate, useNavigate, useParams } from "react-router-dom";
import { AgentSummary } from "@/modules/agents/AgentSummary";
import { Alert, Button, ConfirmDialog, FormPage, InputField, RichTextField, Switch, TextArea } from "@/modules/design_system";
import { AdvancedOnly } from "@/modules/shell";
import { useT } from "@/shared/i18n";
import { useTheme } from "@/shared/theme";
import { BRANCH_COLORS, HUMAN_ICONS, HUMAN_OPTIONS, KIND_ICONS, type HumanOption } from "./nodes";
import { formatMinutes, nextOf, removeStep, reworkOf, tidySystemPool, updateStep, type ProcessDetail, type Step } from "./processApi";
import { ObjectStepFields, applyDraft, draftOf } from "./ObjectStepFields";
import { SourceScopeProvider } from "./SourcePicker";
import { SubprocessFields, type SubprocessDraft } from "./SubprocessFields";
import { useProcess } from "./useProcess";

const WAIT_PRESETS = [5, 15, 60, 1440];

/** Oczekiwanie: czas; ponowienie wcześniejszego kroku to strzałka przeciągnięta z kotwicy na kanwie. */
function WaitFields({ minutes, setMinutes, retries, rounds, setRounds }: { minutes: string; setMinutes: (v: string) => void; retries: boolean; rounds: string; setRounds: (v: string) => void }) {
  const t = useT();
  return (
    <>
      <div className="space-y-2">
        <InputField className="max-w-xs" type="number" label={t("process.wait.minutes")} value={minutes} onChange={setMinutes} required />
        <div className="flex flex-wrap gap-1.5">
          {WAIT_PRESETS.map((m) => (
            <button
              key={m}
              type="button"
              aria-pressed={Number(minutes) === m}
              onClick={() => setMinutes(String(m))}
              className="rounded-full border border-field px-2.5 py-0.5 text-xs text-muted hover:border-accent hover:text-accent aria-pressed:border-accent aria-pressed:bg-accent/10 aria-pressed:text-accent"
            >
              {formatMinutes(m)}
            </button>
          ))}
        </div>
      </div>
      {retries ? (
        <div>
          <InputField className="max-w-xs" type="number" label={t("process.wait.retry_count")} value={rounds} onChange={setRounds} />
          <p className="mt-1 text-xs text-muted">{t("process.wait.retry_hint")}</p>
        </div>
      ) : (
        <p className="text-xs text-muted">{t("process.wait.retry_how")}</p>
      )}
    </>
  );
}

/** Nagłówek każdego kroku: ikona i nazwa rodzaju („Zapis do obiektu”) widoczne bez najeżdżania, pod nimi nazwa kroku. */
export function StepKindHeader({ kind, title, setTitle }: { kind: Step["kind"]; title: string; setTitle: (v: string) => void }) {
  const t = useT();
  const Icon = KIND_ICONS[kind];
  return (
    <div className="space-y-1">
      <p className="flex items-center gap-2 text-xs font-medium uppercase tracking-wide text-muted" data-testid="step-kind">
        <span aria-hidden className="grid h-6 w-6 shrink-0 place-items-center rounded-md bg-accent/10 text-accent">
          <Icon size={14} />
        </span>
        {t(`process.kind_noun.${kind}`)}
      </p>
      <InputField label={t("process.step.title")} value={title} onChange={setTitle} placeholder={t(`process.kind.${kind}`)} />
    </div>
  );
}

/**
 * Formularz kroku — treść kroku: nazwa; zadanie: dodatkowy focus w procesie i udział człowieka (cel pracy jest
 * w definicji agenta — jej podsumowanie obok); bramka: warunki gałęzi; oczekiwanie: czas. Rodzaj, pool, przejścia
 * (strzałki z kotwic) i start widać i zmienia się na kanwie.
 */
function StepForm({ process, existing, save, saveErrors }: { process: ProcessDetail; existing: Step; save: ReturnType<typeof useProcess>["save"]; saveErrors: string[] }) {
  const t = useT();
  const navigate = useNavigate();
  const { resolved: theme } = useTheme();
  const spec = process.spec;
  const base = `/processes/${process.id}`;
  const kind = existing.kind;
  const agentId = spec.pools.find((p) => p.id === existing.pool)?.agent_id ?? null;

  const [title, setTitle] = useState(existing.title);
  const [instructions, setInstructions] = useState(existing.instructions);
  const [maxRounds, setMaxRounds] = useState(String(existing.max_rounds));
  const [minutes, setMinutes] = useState(String(existing.wait_minutes ?? 5));
  const [sub, setSub] = useState<SubprocessDraft>(() => ({ processId: existing.process_id ?? "", minutes: existing.timeout_minutes ? String(existing.timeout_minutes) : "", prompt: existing.param_prompt ?? "", map: existing.param_map ?? {} }));
  const [objectDraft, setObjectDraft] = useState(() => draftOf(existing));
  const hasRework = !!reworkOf(spec, existing.id);
  const [human, setHuman] = useState<Record<HumanOption, boolean>>({ ask_human: !!existing.ask_human, approval: !!existing.approval });
  const [conditions, setConditions] = useState(() => nextOf(spec, existing.id).map((e) => e.condition));
  const [busy, setBusy] = useState(false);
  const [deleting, setDeleting] = useState(false);

  const submit = async () => {
    setBusy(true);
    const edited: Step = {
      ...existing,
      title: title.trim() || t(`process.kind.${kind}`),
      instructions: kind === "end" || kind === "wait" || kind === "object_save" || kind === "object_read" ? "" : instructions,
      ask_human: kind === "task" && human.ask_human,
      approval: kind === "task" && human.approval,
      max_rounds: Math.min(10, Math.max(1, Number(maxRounds) || 3)),
      ...(kind === "wait" ? { wait_minutes: Math.max(1, Number(minutes) || 5) } : {}),
      ...(kind === "subprocess" ? { process_id: sub.processId || null, timeout_minutes: Number(sub.minutes) >= 1 ? Math.floor(Number(sub.minutes)) : null, param_prompt: sub.prompt.trim(), param_map: Object.fromEntries(Object.entries(sub.map).filter(([, v]) => v.trim() && v !== "ask:")) } : {}),
    };
    // pierwszy wybór podprocesu: bloczek staje w torze agenta, który zaczyna podproces (tylko układ, użytkownik może go przenieść)
    const home = kind === "subprocess" && !existing.process_id && sub.startAgentId && spec.pools.find((p) => p.id === existing.pool)?.system ? spec.pools.find((p) => p.agent_id === sub.startAgentId && !p.system) : undefined;
    if (home) edited.pool = home.id;
    const step = kind === "object_save" || kind === "object_read" ? applyDraft(edited, objectDraft) : edited;
    const saved = await save(home ? tidySystemPool(updateStep(spec, step, conditions)) : updateStep(spec, step, conditions));
    setBusy(false);
    if (saved) navigate(base, { replace: true });
  };

  const remove = async () => {
    if (await save(removeStep(spec, existing.id))) navigate(base, { replace: true });
    setDeleting(false);
  };

  const palette = BRANCH_COLORS[theme];
  return (
    <FormPage
      title={existing.title}
      crumbs={[
        { label: t("nav.processes"), to: "/processes" },
        { label: process.name, to: base },
      ]}
      cancelTo={base}
      onSubmit={submit}
      busy={busy}
      errors={saveErrors}
      extraActions={
        <Button variant="ghost" aria-label={t("process.step.delete")} onClick={() => setDeleting(true)}>
          <Trash2 size={14} aria-hidden />
        </Button>
      }
      aside={agentId && kind === "task" ? <AgentSummary agentId={agentId} /> : undefined}
    >
      <StepKindHeader kind={kind} title={title} setTitle={setTitle} />
      {kind === "gate" && <TextArea label={t("process.instructions.gate")} value={instructions} onChange={setInstructions} rows={2} />}
      {kind === "task" && <RichTextField label={t("process.instructions.task")} value={instructions} onChange={setInstructions} placeholder={t("process.instructions.task_placeholder")} minRows={3} />}
      {kind === "subprocess" && <TextArea label={t("process.instructions.sub")} value={instructions} onChange={setInstructions} rows={2} />}
      {kind === "subprocess" && <SubprocessFields spec={spec} selfId={process.id} stepId={existing.id} draft={sub} setDraft={setSub} />}
      {(kind === "object_save" || kind === "object_read") && <ObjectStepFields spec={spec} step={existing} draft={objectDraft} setDraft={setObjectDraft} />}
      {kind === "wait" && <WaitFields minutes={minutes} setMinutes={setMinutes} retries={hasRework} rounds={maxRounds} setRounds={setMaxRounds} />}
      {kind === "task" && (
        <fieldset className="space-y-2">
          <legend className="mb-1 text-sm text-muted">{t("process.human")}</legend>
          {HUMAN_OPTIONS.map((h) => {
            const HumanIcon = HUMAN_ICONS[h];
            return (
              <div key={h} className="flex items-start gap-2">
                <HumanIcon size={16} aria-hidden className="mt-0.5 shrink-0 text-success" />
                <span className="min-w-0">
                  <Switch checked={human[h]} onChange={(on) => setHuman({ ...human, [h]: on })} label={t(`process.step.${h}`)} />
                  <span className="block pl-11 text-xs text-muted">{t(`process.step.${h}_hint`)}</span>
                </span>
              </div>
            );
          })}
        </fieldset>
      )}

      {kind === "gate" && (
        <fieldset className="space-y-2">
          <legend className="mb-1 text-sm text-muted">{t("process.gate.branches")}</legend>
          {conditions.length === 0 && <p className="text-sm text-muted">{t("process.gate.no_branches")}</p>}
          {conditions.map((c, i) => (
            <div key={i} className="flex items-end gap-2">
              <span aria-hidden className="mb-2.5 h-3 w-3 shrink-0 rounded-full" style={{ backgroundColor: palette[i % palette.length] }} />
              <InputField className="flex-1" label={t("process.gate.condition", { n: i + 1 })} value={c} placeholder={t("process.gate.otherwise")} onChange={(v) => setConditions(conditions.map((x, j) => (j === i ? v : x)))} />
            </div>
          ))}
        </fieldset>
      )}
      {kind === "task" && (human.approval || hasRework) && (
        <AdvancedOnly>
          <InputField className="max-w-xs" type="number" label={t("process.step.max_rounds")} value={maxRounds} onChange={setMaxRounds} />
        </AdvancedOnly>
      )}
      <ConfirmDialog open={deleting} onOpenChange={setDeleting} title={t("process.step.delete_title")} message={t("process.step.delete_confirm", { name: existing.title })} confirmLabel={t("common.delete")} onConfirm={remove} />
    </FormPage>
  );
}

/** Podwidok kroku `/processes/:processId/steps/:stepId` — nowe kroki powstają na kanwie. */
export function StepFormPage() {
  const t = useT();
  const { processId = "", stepId = "" } = useParams();
  const { process, error, saveErrors, save } = useProcess(processId);
  if (!process) return error ? <Alert>{error}</Alert> : null;
  const step = process.spec.steps.find((s) => s.id === stepId);
  if (!step) return <Alert>{t("errors.not_found")}</Alert>;
  // zadanie manualne i podgląd mają formularz jako główny widok kroku
  if (step.kind === "manual" || step.kind === "review" || step.kind === "publish") return <Navigate to={`/processes/${process.id}/steps/${step.id}/form`} replace />;
  return (
    <SourceScopeProvider value={{ process, stepId: step.id, crumbs: [process.name, step.title] }}>
      <StepForm key={step.id} process={process} existing={step} save={save} saveErrors={saveErrors} />
    </SourceScopeProvider>
  );
}
