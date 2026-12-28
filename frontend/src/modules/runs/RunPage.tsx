// SPDX-License-Identifier: LicenseRef-ABPM
import { Brain, Download, ExternalLink, FastForward, FileText, Network, Wrench, Play, RotateCw, Square, StepForward, Trash2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Alert, Button, Card, ConfirmDialog, Page } from "@/modules/design_system";
import { AdvancedOnly, useAccess } from "@/modules/shell";
import { ResultKnowledgeCard } from "@/modules/sources";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { Markdown } from "@/shared/markdown";
import { RunBranches } from "./RunBranches";
import { RunEffects } from "./RunEffects";
import { RunForeign } from "./ForeignControl";
import { resumable, RewindDialog } from "./RunRewind";
import { RepairCaseList, useRepairCases } from "./RepairCases";
import { RunInput } from "./RunInput";
import { RunMetricsCard } from "./RunMetrics";
import { RunPlayer } from "./RunPlayer";
import { formatTime, StatusMark } from "./RunsPage";
import { OPEN, POLL_MS, statusKey, type AgentEvent, type RunArtifact, type RunDetail } from "./runsApi";

function Artifacts({ items }: { items: RunArtifact[] }) {
  const t = useT();
  if (!items.length) return null;
  return (
    <ul aria-label={t("chat.results")} className="flex flex-wrap gap-2">
      {items.map((a) => (
        <li key={a.id}>
          {a.kind === "file" ? (
            <a href={`/api/artifacts/${a.id}/download`} className="inline-flex items-center gap-1.5 rounded-md border border-border bg-surface px-2 py-1 text-xs hover:border-accent/60">
              <FileText size={12} aria-hidden />
              {a.name}
              <Download size={12} aria-hidden />
            </a>
          ) : (
            <a href={a.location} target="_blank" rel="noopener noreferrer" className="inline-flex max-w-xs items-center gap-1.5 truncate rounded-md border border-border bg-surface px-2 py-1 text-xs hover:border-accent/60">
              <ExternalLink size={12} aria-hidden />
              <span className="truncate">{a.name}</span>
            </a>
          )}
        </li>
      ))}
    </ul>
  );
}

const short = (v: unknown, max = 300) => {
  const s = typeof v === "string" ? v : JSON.stringify(v);
  return s.length > max ? `${s.slice(0, max)}…` : s;
};

/** Log pracy agenta na żywo (myślenie, narzędzia, odpowiedzi) — odpytuje uruchomienie agenta, dopóki krok trwa. */
function LiveLog({ agentRunId }: { agentRunId: string }) {
  const t = useT();
  const [events, setEvents] = useState<AgentEvent[]>([]);
  useEffect(() => {
    let alive = true;
    const load = () =>
      api<{ events: AgentEvent[] }>(`/runs/${agentRunId}`).then(
        (r) => alive && setEvents(r.events),
        () => undefined,
      );
    void load();
    const timer = setInterval(() => void load(), POLL_MS);
    return () => {
      alive = false;
      clearInterval(timer);
    };
  }, [agentRunId]);
  const shown = events.filter((e) => ["thinking", "text", "tool_use", "tool_result", "delegation"].includes(e.kind)).slice(-40);
  return (
    <Card title={t("run.live.title")} collapseKey="run.live">
      {shown.length === 0 ? (
        <p className="text-xs text-muted">{t("run.live.empty")}</p>
      ) : (
        <ol aria-label={t("run.live.title")} className="max-h-96 space-y-2 overflow-y-auto overflow-x-hidden text-xs">
          {shown.map((e) => (
            <li key={e.seq} className="flex gap-2">
              <span className="mt-0.5 shrink-0 text-muted" aria-hidden>
                {e.kind === "thinking" ? <Brain size={12} /> : e.kind === "text" ? null : e.kind === "delegation" ? <Network size={12} /> : <Wrench size={12} />}
              </span>
              {e.kind === "delegation" ? (
                <details className="min-w-0 flex-1" open={e.data.status === "running"}>
                  <summary className="cursor-pointer break-words">
                    <span className="font-medium">{t("run.live.delegation")}: {String(e.data.agent_name ?? "")}</span> <span className="text-muted">({String(e.data.status ?? "")}{typeof e.data.cost_usd === "number" ? `, $${e.data.cost_usd.toFixed(3)}` : ""})</span>
                  </summary>
                  <p className="whitespace-pre-wrap break-words text-muted">{short(e.data.task ?? "", 600)}</p>
                  {Boolean(e.data.result || e.data.error) && <p className="mt-1 whitespace-pre-wrap break-words">{short(e.data.result || e.data.error, 600)}</p>}
                </details>
              ) : (
              <span className={e.kind === "thinking" ? "whitespace-pre-wrap italic text-muted" : "min-w-0 whitespace-pre-wrap break-words"}>
                {e.kind === "thinking" && <span className="font-medium not-italic">{t("run.live.thinking")}: </span>}
                {e.kind === "tool_use" && <span className="font-medium">{t("run.live.tool")}: {String(e.data.name ?? "")} </span>}
                {e.kind === "tool_result" && <span className="font-medium">{t("run.live.result")}: </span>}
                {e.kind === "tool_use" ? short(e.data.input) : short(e.data.text ?? e.data.content ?? "", 600)}
              </span>
              )}
            </li>
          ))}
        </ol>
      )}
    </Card>
  );
}

/** Widok wyniku `/runs/:runId`: na co czeka proces, wynik z linkami, kolejne kroki z tym, co zrobił agent. */
export function RunPage() {
  const { canOpen } = useAccess();
  const t = useT();
  const { runId = "" } = useParams();
  const { items: repairs, pager: repairsPager } = useRepairCases({ runId });
  const [run, setRun] = useState<RunDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [live, setLive] = useState(true);

  const load = useCallback(
    () =>
      api<RunDetail>(`/process-runs/${runId}`).then(
        (r) => (setRun(r), setError(null)),
        (e: unknown) => setError(humanMessage(e)),
      ),
    [runId],
  );
  useEffect(() => {
    api<{ items: { key: string; value: unknown }[] }>("/settings").then(
      (r) => setLive(r.items.find((i) => i.key === "ui.live_agent_log")?.value !== false),
      () => undefined,
    );
  }, []);
  const open = run ? OPEN.includes(run.status) : true;
  useEffect(() => {
    void load();
    if (!open) return;
    const timer = setInterval(() => void load(), POLL_MS);
    return () => clearInterval(timer);
  }, [load, open]);

  const [rewind, setRewind] = useState<"resume" | "continue" | null>(null);
  const post = async (path: "resume" | "continue") => {
    setBusy(true);
    try {
      setRun(await api<RunDetail>(`/process-runs/${runId}/${path}`, { method: "POST" }));
      setError(null);
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };

  const [deleting, setDeleting] = useState(false);
  const navigate = useNavigate();
  const remove = async () => {
    try {
      await api(`/process-runs/${runId}`, { method: "DELETE" });
      navigate("/runs", { replace: true });
    } catch (e) {
      setError(humanMessage(e));
      setDeleting(false);
    }
  };

  const cancel = async () => {
    setBusy(true);
    try {
      setRun(await api<RunDetail>(`/process-runs/${runId}/cancel`, { method: "POST" }));
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };

  if (!run) return error ? <Alert>{error}</Alert> : null;
  const artifacts = run.steps.flatMap((s) => s.artifacts);
  const paused = run.status === "paused" || !!run.branches?.some((b) => b.status === "paused");
  const goOn = paused && (
    <>
      <Button variant="primary" onClick={() => void post("continue")} busy={busy}>
        <FastForward size={14} aria-hidden />
        {t("run.go_on")}
      </Button>
      <Button onClick={() => setRewind("continue")}>{t("run.stop_before")}</Button>
    </>
  );
  return (
    <Page
      title={run.name}
      crumbs={[{ label: t("nav.runs"), to: "/runs" }]}
      actions={
        open ? (
          <>
            {goOn}
            <Button onClick={() => void cancel()} busy={busy}>
              <Square size={14} aria-hidden />
              {t("run.cancel")}
            </Button>
          </>
        ) : (
          <>
            {run.current_step && (run.status === "failed" || run.status === "cancelled") && (
              <Button variant="primary" onClick={() => void post("resume")} busy={busy}>
                <RotateCw size={14} aria-hidden />
                {t("run.resume")}
              </Button>
            )}
            {resumable(run).length > 0 && (
              <Button onClick={() => setRewind("resume")}>
                <StepForward size={14} aria-hidden />
                {t("run.resume_from")}
              </Button>
            )}
          <Link to={`/runs/new?from_run=${run.id}`} className="inline-flex items-center gap-1.5 rounded-md border border-border px-3 py-1.5 text-sm hover:bg-surface">
            <Play size={14} aria-hidden />
            {t("run.continue")}
          </Link>
          <Button variant="ghost" aria-label={t("run.delete")} title={t("run.delete")} onClick={() => setDeleting(true)}>
            <Trash2 size={14} aria-hidden />
          </Button>
          </>
        )
      }
    >
      {error && <Alert>{error}</Alert>}
      <RewindDialog run={run} mode={rewind} onClose={() => setRewind(null)} onDone={setRun} />
      <ConfirmDialog open={deleting} onOpenChange={setDeleting} title={t("run.delete_title")} message={t("run.delete_confirm", { name: run.name })} confirmLabel={t("common.delete")} onConfirm={remove} />
      <Card>
        <div className="flex items-center gap-3">
          <StatusMark status={run.status} size={22} />
          <div className="min-w-0 flex-1">
            <p className="text-sm font-medium">{t(run.status === "waiting_time" && !run.wake_at && !run.waiting_lock && !run.waiting_effect && !run.waiting_checkpoint && run.branches?.length ? "run.status.waiting_branches" : statusKey(run))}</p>
            {run.parent_run_id && (
              <Link to={`/runs/${run.parent_run_id}`} className="text-xs link">
                {t("run.branch_of", { name: run.branch_name ?? "" })}
              </Link>
            )}
            {run.waiting_lock && <p className="text-xs text-muted">{t("run.waiting_lock", { holder: run.waiting_lock })}</p>}
            <p className="truncate text-xs text-muted">
              {run.status === "running" && run.current_title
                ? t("run.now", { step: run.current_title })
                : run.status === "waiting_time" && run.wake_at
                  ? t("run.wake", { at: formatTime(run.wake_at) })
                  : t("run.started", { at: formatTime(run.created_at) })}
            </p>
            {run.source && run.source.kind !== "manual" && (
              <p className="truncate text-xs text-muted">{run.source.label ? t(`run.source.${run.source.kind}_label`, { label: run.source.label }) : t(`run.source.${run.source.kind}`)}</p>
            )}
            {run.process_id && run.process_version ? (
              canOpen(`/processes/${run.process_id}`) ? (
                <Link to={`/processes/${run.process_id}/history`} className="text-xs link">
                  {t("run.process_version", { version: run.process_version })}
                </Link>
              ) : (
                <p className="text-xs text-muted">{t("run.process_version", { version: run.process_version })}</p>
              )
            ) : null}
          </div>
        </div>
        {run.tasks.length > 0 && (
          <ul aria-label={t("run.status.waiting_human")} className="space-y-1 text-sm">
            {run.tasks.map((task) => (
              <li key={task.id}>
                <Link to={`/tasks?run=${run.id}&task=${task.id}`} className="link">
                  {task.title}
                </Link>
              </li>
            ))}
          </ul>
        )}
        {run.error && (run.status === "failed" || run.status === "cancelled") && <Alert>{run.error}</Alert>}
        {!!run.rolled_back && <p className="rounded-md border border-warning/50 bg-warning/10 px-3 py-2 text-sm">{t("run.rolled_back", { count: run.rolled_back })}</p>}
        {run.lost_race && <p className="text-xs text-muted">{t("run.lost_race")}</p>}
        {run.repair && run.status === "failed" && (
          <p className="rounded-md border border-accent/50 bg-accent/10 px-3 py-2 text-sm">
            {t("repair.run_waiting")}{" "}
            <Link to="/tasks" className="link">
              {t("repair.open_tasks")}
            </Link>
          </p>
        )}
        {run.handled_error && <p className="rounded-md border border-warning/50 bg-warning/10 px-3 py-2 text-sm">{t("run.handled_error", { step: run.handled_error.title, message: run.handled_error.message })}</p>}
      </Card>
      {run.summary && (
        <Card title={t("run.summary")} collapseKey="run.summary">
          <p className="text-sm">{run.summary}</p>
        </Card>
      )}
      {live && run.status === "running" && (() => {
        const working = run.steps.find((s) => s.status === "running" && s.agent_run_id);
        return working?.agent_run_id ? <LiveLog agentRunId={working.agent_run_id} /> : null;
      })()}
      {run.status === "succeeded" && run.result && (
        <Card title={t("run.result")} collapseKey="run.result">
          <Markdown text={run.result} />
          <Artifacts items={artifacts} />
        </Card>
      )}
      {!open && <ResultKnowledgeCard runId={run.id} />}
      <RunEffects key={run.id} runId={run.id} open={open} />
      <RunForeign key={`foreign-${run.id}`} runId={run.id} open={open} />
      <RunBranches branches={run.branches ?? []} />
      {run.steps.length > 0 && <RunPlayer runId={run.id} processId={run.process_id} status={run.status} />}
      {repairs && repairs.length > 0 && (
        <Card title={t("nav.repairs")} collapseKey="run.repairs">
          <RepairCaseList items={repairs} />
          {repairsPager}
        </Card>
      )}
      <AdvancedOnly>
        <RunMetricsCard metrics={run.metrics} />
      </AdvancedOnly>
      {run.input && (
        <Card title={t("run.input")}>
          <details>
            <summary className="cursor-pointer text-xs text-muted hover:text-text">{t("run.show_input")}</summary>
            <div className="mt-2">
              <RunInput text={run.input} />
            </div>
          </details>
        </Card>
      )}
    </Page>
  );
}
