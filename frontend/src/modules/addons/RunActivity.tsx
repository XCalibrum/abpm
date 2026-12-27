// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Przebieg procesu tylko do odczytu dla dodatków (`window.XBPM.panels.RunActivity`): kroki na żywo, a pod krokiem
 * agenta to samo, co widać w czacie (teksty i narzędzia).
 */
import { ChevronDown, ChevronRight } from "lucide-react";
import { useEffect, useState } from "react";
import { SubRunTimeline } from "@/modules/chat/Delegations";
import { Button, LinkButton, ProgressIndicator } from "@/modules/design_system";
import { OPEN, POLL_MS, type RunDetail, type RunStep } from "@/modules/runs/runsApi";
import { StatusMark } from "@/modules/runs/RunsPage";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";

/** Narzędzia w przebiegu pokazują nazwy z katalogu, tu wystarczy ich nazwa techniczna. */
const NO_LABELS: Record<string, string> = {};

function Step({ step }: { step: RunStep }) {
  const t = useT();
  const running = step.status === "running";
  // trwający krok agenta jest rozwinięty, dopóki człowiek sam nie zdecyduje
  const [chosen, setChosen] = useState<boolean | null>(null);
  const open = chosen ?? running;
  const expandable = !!step.agent_run_id || !!step.output;
  return (
    <li className="space-y-2 rounded-lg border border-border p-3">
      <div className="flex items-center gap-2 text-sm">
        {expandable && (
          <Button variant="ghost" className="h-6 w-6 p-0" aria-expanded={open} aria-label={t("delegation.open_named", { name: step.title })} onClick={() => setChosen(!open)}>
            {open ? <ChevronDown size={14} aria-hidden /> : <ChevronRight size={14} aria-hidden />}
          </Button>
        )}
        <span className="min-w-0 flex-1 break-words font-medium">{step.title}</span>
        <span className="shrink-0 text-xs text-muted">{t(`run.step.${step.status}`)}</span>
      </div>
      {open && step.agent_run_id && <SubRunTimeline runId={step.agent_run_id} labels={NO_LABELS} />}
      {open && !step.agent_run_id && step.output && <p className="whitespace-pre-wrap break-words text-sm text-muted">{step.output}</p>}
    </li>
  );
}

export function RunActivity({ runId }: { runId: string }) {
  const t = useT();
  const [run, setRun] = useState<RunDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const finished = !!run && !OPEN.includes(run.status);

  useEffect(() => {
    setRun(null);
    setError(null);
  }, [runId]);
  useEffect(() => {
    if (finished) return;
    let live = true;
    const load = () =>
      api<RunDetail>(`/process-runs/${runId}`).then(
        (r) => live && (setRun(r), setError(null)),
        (e: unknown) => live && setError(humanMessage(e)),
      );
    void load();
    const timer = window.setInterval(() => void load(), POLL_MS);
    return () => {
      live = false;
      window.clearInterval(timer);
    };
  }, [runId, finished]);

  if (error && !run) return <p role="alert" className="text-sm text-danger">{error}</p>;
  if (!run || run.id !== runId) return <ProgressIndicator active />;
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        <StatusMark status={run.status} />
        <p className="min-w-0 flex-1 break-words text-sm font-semibold">{run.name}</p>
        <LinkButton to={`/runs/${run.id}`}>{t("task.open_run")}</LinkButton>
      </div>
      {OPEN.includes(run.status) && <ProgressIndicator active />}
      <ul className="space-y-2">
        {run.steps.map((s) => (
          <Step key={s.id} step={s} />
        ))}
      </ul>
      {run.error && !OPEN.includes(run.status) && <p role="alert" className="break-words text-sm text-danger">{run.error}</p>}
    </div>
  );
}

/** Przebieg agenta tylko do odczytu (`window.XBPM.panels.AgentActivity`): teksty, narzędzia i wynik na żywo. */
export function AgentActivity({ runId }: { runId: string }) {
  return <SubRunTimeline key={runId} runId={runId} labels={NO_LABELS} />;
}
