// SPDX-License-Identifier: LicenseRef-ABPM
import { Trash2 } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Navigate, useNavigate, useParams } from "react-router-dom";
import { AgentSummary } from "@/modules/agents/AgentSummary";
import { Alert, Button, ConfirmDialog, FormPage, InfoTip, InputField, RichTextField, Segmented, Switch, TextArea } from "@/modules/design_system";
import { AdvancedOnly } from "@/modules/shell";
import { useT } from "@/shared/i18n";
import { useTheme } from "@/shared/theme";
import { BRANCH_COLORS, HUMAN_ICONS, HUMAN_OPTIONS, KIND_ICONS, type HumanOption } from "./nodes";
import { externalEffects, forkBody } from "./forks";
import { setParallel } from "./joins";
import { ForkFields, JoinFields, type ForkDraft } from "./ForkFields";
import { formatMinutes, nextOf, removeStep, reworkOf, RULE_OPS, tidySystemPool, updateStep, type ProcessDetail, type Rule, type Step } from "./processApi";
import { ObjectStepFields, applyDraft, draftOf } from "./ObjectStepFields";
import { ScriptFields, applyScriptDraft, scriptDraftOf } from "./ScriptFields";
import { SkipHoldSwitch } from "./SkipHoldSwitch";
import { ServiceCallFields, applyServiceDraft, serviceDraftOf } from "./ServiceCallFields";
import { SourceButton, SourceScopeProvider } from "./SourcePicker";
import { opLabel } from "./sourceExpr";
import { SubprocessFields, type SubprocessDraft } from "./SubprocessFields";
import { ToolScopeField } from "./ToolScopeField";
import { PresenceMark } from "@/modules/presence";
import { SyncNotice } from "./SyncNotice";
import { useProcess } from "./useProcess";
import { useTouched } from "./useTouched";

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

/** Ustawienia „Pętli”: po elementach listy albo zadaną liczbę razy, zawsze z limitem przejść. */
export interface LoopDraft {
  mode: "list" | "count";
  items: string;
  count: string;
  countFrom: string;
  max: string;
}

function LoopFields({ draft, setDraft }: { draft: LoopDraft; setDraft: (d: LoopDraft) => void }) {
  const t = useT();
  const set = (patch: Partial<LoopDraft>) => setDraft({ ...draft, ...patch });
  return (
    <>
      <Segmented
        label={t("process.loop.mode")}
        value={draft.mode}
        onChange={(mode) => set({ mode })}
        options={[
          { value: "list", label: t("process.loop.mode_list") },
          { value: "count", label: t("process.loop.mode_count") },
        ]}
      />
      {draft.mode === "list" ? (
        <div className="space-y-1">
          <SourceButton label={t("process.loop.items")} value={draft.items} allowConst={false} onChange={(items) => set({ items })} />
          <p className="text-xs text-muted">{t("process.loop.items_hint")}</p>
        </div>
      ) : (
        <>
          <InputField className="max-w-xs" type="number" label={t("process.loop.count")} value={draft.count} onChange={(count) => set({ count })} />
          <SourceButton label={t("process.loop.count_from")} value={draft.countFrom} allowConst={false} onChange={(countFrom) => set({ countFrom })} />
        </>
      )}
      <div>
        <InputField className="max-w-xs" type="number" label={t("process.loop.max")} value={draft.max} onChange={(max) => set({ max })} />
        <p className="mt-1 text-xs text-muted">{t("process.loop.max_hint")}</p>
      </div>
    </>
  );
}

function LoopEndInfo({ loopTitle }: { loopTitle: string }) {
  const t = useT();
  return <p className="text-sm text-muted">{t("process.loop.end_of", { name: loopTitle })}</p>;
}

interface Branch {
  target: string;
  condition: string;
  rule: Rule;
}

/**
 * Gałęzie bramki: warunki słowne (drogę wybiera AI) albo warunki z danych (porównanie bez AI). Gałąź bez warunku
 * to „w pozostałych przypadkach”.
 */
function GateFields({ dataOnly, byData, setByData, branches, setBranches, question, setQuestion }: { dataOnly: boolean; byData: boolean; setByData: (v: boolean) => void; branches: Branch[]; setBranches: (v: Branch[]) => void; question: string; setQuestion: (v: string) => void }) {
  const t = useT();
  const { resolved: theme } = useTheme();
  const palette = BRANCH_COLORS[theme];
  const patch = (i: number, part: Partial<Branch>) => setBranches(branches.map((b, j) => (j === i ? { ...b, ...part } : b)));
  const dot = (i: number, className: string) => <span aria-hidden className={`${className} h-3 w-3 shrink-0 rounded-full`} style={{ backgroundColor: palette[i % palette.length] }} />;
  return (
    <>
      {branches.length > 0 && !dataOnly && (
        <Segmented
          label={t("process.gate.mode")}
          value={byData ? "data" : "ai"}
          onChange={(v) => setByData(v === "data")}
          options={[
            { value: "ai", label: t("process.gate.mode_ai") },
            { value: "data", label: t("process.gate.mode_data") },
          ]}
        />
      )}
      {!byData && !dataOnly && <TextArea label={t("process.instructions.gate")} value={question} onChange={setQuestion} rows={2} />}
      <fieldset className="space-y-3">
        <legend className="mb-1 text-sm text-muted">{t("process.gate.branches")}</legend>
        {branches.length === 0 && <p className="text-sm text-muted">{t("process.gate.no_branches")}</p>}
        {branches.map((b, i) =>
          byData ? (
            <div key={i} role="group" aria-label={t("process.gate.way_to", { name: b.target })} className="space-y-2">
              <p className="flex items-center gap-2 text-sm">
                {dot(i, "")}
                {t("process.gate.way_to", { name: b.target })}
              </p>
              <SourceButton label={t("process.gate.value_from", { n: i + 1 })} value={b.rule.source} allowConst={false} onChange={(source) => patch(i, { rule: { ...b.rule, source } })} />
              {b.rule.source ? (
                <div className="flex flex-wrap items-end gap-2">
                  <Segmented label={t("process.gate.op", { n: i + 1 })} value={b.rule.op} onChange={(op) => patch(i, { rule: { ...b.rule, op } })} options={RULE_OPS.map((op) => ({ value: op, label: opLabel(op, t) }))} />
                  <InputField className="min-w-40 flex-1" label={t("process.gate.value", { n: i + 1 })} value={b.rule.value} onChange={(value) => patch(i, { rule: { ...b.rule, value } })} />
                </div>
              ) : (
                <p className="text-xs text-muted">{t("process.gate.otherwise")}</p>
              )}
            </div>
          ) : (
            <div key={i} className="flex items-end gap-2">
              {dot(i, "mb-2.5")}
              <InputField className="flex-1" label={t("process.gate.condition", { n: i + 1 })} value={b.condition} placeholder={t("process.gate.otherwise")} onChange={(condition) => patch(i, { condition })} />
            </div>
          ),
        )}
      </fieldset>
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
function StepForm({ process, existing, save, saveErrors, notice, touch }: { process: ProcessDetail; existing: Step; save: ReturnType<typeof useProcess>["save"]; saveErrors: string[]; notice: ReactNode; touch: ReturnType<typeof useTouched>["props"] }) {
  const t = useT();
  const navigate = useNavigate();
  const spec = process.spec;
  const base = `/processes/${process.id}`;
  // bramka to jeden bloczek: „jedna droga” albo „wszystkie naraz” (w definicji `gate` i `fork`)
  const isGateway = existing.kind === "gate" || existing.kind === "fork";
  const [parallel, setParallelDraft] = useState(existing.kind === "fork");
  const kind: Step["kind"] = isGateway ? (parallel ? "fork" : "gate") : existing.kind;
  const preview = isGateway ? setParallel(spec, existing.id, parallel, t("process.kind.join")) : spec;
  const agentId = spec.pools.find((p) => p.id === existing.pool)?.agent_id ?? null;

  const [title, setTitle] = useState(existing.title);
  const [instructions, setInstructions] = useState(existing.instructions);
  const [scope, setScope] = useState(existing.scope ?? null);
  const [scopeFallback, setScopeFallback] = useState(existing.scope_fallback ?? true);
  const [proof, setProof] = useState(!!existing.proof);
  const [maxRounds, setMaxRounds] = useState(String(existing.max_rounds));
  const [minutes, setMinutes] = useState(String(existing.wait_minutes ?? 5));
  const [sub, setSub] = useState<SubprocessDraft>(() => ({ processId: existing.process_id ?? "", minutes: existing.timeout_minutes ? String(existing.timeout_minutes) : "", prompt: existing.param_prompt ?? "", map: existing.param_map ?? {} }));
  const [objectDraft, setObjectDraft] = useState(() => draftOf(existing));
  const [serviceDraft, setServiceDraft] = useState(() => serviceDraftOf(existing));
  const [scriptDraft, setScriptDraft] = useState(() => scriptDraftOf(existing));
  const [skipHold, setSkipHold] = useState(!!existing.skip_hold);
  const hasRework = !!reworkOf(spec, existing.id);
  const [human, setHuman] = useState<Record<HumanOption, boolean>>({ ask_human: !!existing.ask_human, approval: !!existing.approval });
  const [branches, setBranches] = useState<Branch[]>(() =>
    nextOf(spec, existing.id).map((e) => ({ target: spec.steps.find((s) => s.id === e.target)?.title ?? e.target, condition: e.condition, rule: e.when ?? { source: "", op: "eq", value: "" } })),
  );
  const [byData, setByData] = useState(() => nextOf(spec, existing.id).some((e) => e.when));
  const [loopDraft, setLoopDraft] = useState<LoopDraft>(() => ({ mode: existing.loop_mode ?? "list", items: existing.loop_items ?? "", count: String(existing.loop_count ?? 3), countFrom: existing.loop_count_from ?? "", max: String(existing.loop_max ?? 100) }));
  const [forkDraft, setForkDraft] = useState<ForkDraft>(() => ({ names: existing.branch_names ?? [], transaction: !!existing.transaction, timeout: String(existing.lock_timeout_seconds ?? 300) }));
  const [joinMode, setJoinMode] = useState(existing.join_mode ?? "all");
  const loopStart = kind === "loop_end" ? spec.steps.find((s) => s.id === existing.loop_of) : undefined;
  const [busy, setBusy] = useState(false);
  const [deleting, setDeleting] = useState(false);

  const submit = async () => {
    setBusy(true);
    const edited: Step = {
      ...existing,
      kind,
      title: title.trim() || t(`process.kind.${kind}`),
      instructions: kind === "end" || kind === "wait" || kind === "object_save" || kind === "object_read" || kind === "service_call" || kind === "script" || kind === "loop" || kind === "loop_end" || kind === "fork" || kind === "join" ? "" : instructions,
      ask_human: kind === "task" && human.ask_human,
      approval: kind === "task" && human.approval,
      ...(kind === "task" ? { scope, scope_fallback: scopeFallback, skip_hold: skipHold, proof } : {}),
      max_rounds: Math.min(10, Math.max(1, Number(maxRounds) || 3)),
      ...(kind === "fork" ? { branch_names: forkDraft.names.map((n) => n.trim()), transaction: forkDraft.transaction, lock_timeout_seconds: Math.min(86400, Math.max(1, Math.floor(Number(forkDraft.timeout) || 300))) } : {}),
      ...(kind === "join" ? { join_mode: joinMode } : {}),
      ...(kind === "wait" ? { wait_minutes: Math.max(1, Number(minutes) || 5) } : {}),
      ...(kind === "loop" ? { loop_mode: loopDraft.mode, loop_items: loopDraft.mode === "list" ? loopDraft.items : "", loop_count: Math.min(1000, Math.max(1, Math.floor(Number(loopDraft.count) || 1))), loop_count_from: loopDraft.mode === "count" ? loopDraft.countFrom : "", loop_max: Math.min(1000, Math.max(1, Math.floor(Number(loopDraft.max) || 100))) } : {}),
      ...(kind === "subprocess" ? { process_id: sub.processId || null, timeout_minutes: Number(sub.minutes) >= 1 ? Math.floor(Number(sub.minutes)) : null, param_prompt: sub.prompt.trim(), param_map: Object.fromEntries(Object.entries(sub.map).filter(([, v]) => v.trim() && v !== "ask:")) } : {}),
    };
    // pierwszy wybór podprocesu: bloczek staje w torze agenta, który zaczyna podproces (tylko układ, użytkownik może go przenieść)
    const home = kind === "subprocess" && !existing.process_id && sub.startAgentId && spec.pools.find((p) => p.id === existing.pool)?.system ? spec.pools.find((p) => p.agent_id === sub.startAgentId && !p.system) : undefined;
    if (home) edited.pool = home.id;
    const step = kind === "object_save" || kind === "object_read" ? applyDraft(edited, objectDraft) : kind === "service_call" ? applyServiceDraft(edited, serviceDraft) : kind === "script" ? applyScriptDraft(edited, scriptDraft) : edited;
    // bramka ma jeden rodzaj warunków: drugi znika przy zapisie
    const conditions = branches.map((b) => (byData ? "" : b.condition));
    const rules = branches.map((b) => (byData && b.rule.source ? { ...b.rule, value: b.rule.value.trim() } : null));
    const saved = await save((fresh) => {
      if (!fresh.steps.some((s) => s.id === step.id)) return null;
      const next = updateStep(isGateway ? setParallel(fresh, step.id, parallel, t("process.kind.join")) : fresh, step, conditions, rules);
      return home ? tidySystemPool(next) : next;
    });
    setBusy(false);
    if (saved) navigate(base, { replace: true });
  };

  const remove = async () => {
    if (await save((fresh) => removeStep(fresh, existing.id))) navigate(base, { replace: true });
    setDeleting(false);
  };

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
        <>
        <PresenceMark kind="process" id={process.id} />
        {kind !== "join" && (
          <Button variant="ghost" aria-label={t("process.step.delete")} onClick={() => setDeleting(true)}>
            <Trash2 size={14} aria-hidden />
          </Button>
        )}
        </>
      }
      aside={agentId && kind === "task" ? <AgentSummary agentId={agentId} /> : undefined}
    >
      {notice}
      <div className="space-y-4" {...touch}>
      <StepKindHeader kind={kind} title={title} setTitle={setTitle} />
      {kind === "task" && <RichTextField label={t("process.instructions.task")} value={instructions} onChange={setInstructions} placeholder={t("process.instructions.task_placeholder")} minRows={3} />}
      {kind === "task" && agentId && <ToolScopeField agentId={agentId} scope={scope} setScope={setScope} fallback={scopeFallback} setFallback={setScopeFallback} />}
      {kind === "task" && (
        <div className="flex items-center gap-1">
          <Switch checked={proof} onChange={setProof} label={t("proof.option")} />
          <InfoTip text={t("proof.option.info")} label={t("proof.option")} />
        </div>
      )}
      {kind === "subprocess" && <TextArea label={t("process.instructions.sub")} value={instructions} onChange={setInstructions} rows={2} />}
      {kind === "subprocess" && <SubprocessFields spec={spec} selfId={process.id} stepId={existing.id} draft={sub} setDraft={setSub} />}
      {(kind === "object_save" || kind === "object_read") && <ObjectStepFields spec={spec} step={existing} draft={objectDraft} setDraft={setObjectDraft} />}
      {kind === "service_call" && <ServiceCallFields draft={serviceDraft} setDraft={setServiceDraft} />}
      {kind === "script" && <ScriptFields draft={scriptDraft} setDraft={setScriptDraft} />}
      {isGateway && (
        <Segmented
          label={t("process.gate.ways")}
          value={parallel ? "all" : "one"}
          onChange={(v) => setParallelDraft(v === "all")}
          options={[
            { value: "one", label: t("process.gate.ways_one") },
            { value: "all", label: t("process.gate.ways_all") },
          ]}
        />
      )}
      {kind === "fork" && <ForkFields targets={nextOf(preview, existing.id).map((e) => preview.steps.find((s) => s.id === e.target)?.title ?? e.target)} draft={forkDraft} setDraft={setForkDraft} effects={externalEffects(preview, existing.id).map((s) => s.title)} agents={forkBody(preview, existing.id).filter((s) => s.kind === "task").length} />}
      {kind === "join" && <JoinFields mode={joinMode} setMode={setJoinMode} />}
      {kind === "loop" && <LoopFields draft={loopDraft} setDraft={setLoopDraft} />}
      {kind === "loop_end" && <LoopEndInfo loopTitle={loopStart?.title ?? ""} />}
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

      {kind === "gate" && <GateFields dataOnly={!!spec.pools.find((p) => p.id === existing.pool)?.system} byData={byData || !!spec.pools.find((p) => p.id === existing.pool)?.system} setByData={setByData} branches={branches} setBranches={setBranches} question={instructions} setQuestion={setInstructions} />}
      {kind === "task" && (
        <AdvancedOnly>
          <SkipHoldSwitch checked={skipHold} onChange={setSkipHold} />
        </AdvancedOnly>
      )}
      {kind === "task" && (human.approval || hasRework) && (
        <AdvancedOnly>
          <InputField className="max-w-xs" type="number" label={t("process.step.max_rounds")} value={maxRounds} onChange={setMaxRounds} />
        </AdvancedOnly>
      )}
      </div>
      <ConfirmDialog open={deleting} onOpenChange={setDeleting} title={t("process.step.delete_title")} message={t("process.step.delete_confirm", { name: existing.title })} confirmLabel={t("common.delete")} onConfirm={remove} />
    </FormPage>
  );
}

/** Podwidok kroku `/processes/:processId/steps/:stepId` — nowe kroki powstają na kanwie. */
export function StepFormPage() {
  const t = useT();
  const { processId = "", stepId = "" } = useParams();
  const touched = useTouched();
  const navigate = useNavigate();
  const { process, error, saveErrors, save, conflict, stale, epoch, load, overwrite } = useProcess(processId, { dirty: touched.dirty });
  if (!process) return error ? <Alert>{error}</Alert> : null;
  const step = process.spec.steps.find((s) => s.id === stepId);
  if (!step) return <Alert>{t("errors.not_found")}</Alert>;
  // zadanie manualne i podgląd mają formularz jako główny widok kroku
  if (step.kind === "manual" || step.kind === "review" || step.kind === "publish") return <Navigate to={`/processes/${process.id}/steps/${step.id}/form`} replace />;
  return (
    <SourceScopeProvider value={{ process, stepId: step.id, crumbs: [process.name, step.title] }}>
      <StepForm
        key={`${step.id}:${epoch}`}
        process={process}
        existing={step}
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
