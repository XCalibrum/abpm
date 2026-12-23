// SPDX-License-Identifier: LicenseRef-ABPM
import { ListTodo, Play, X } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Button, Card } from "@/modules/design_system";
import { LoginOctopus, type OctoMood } from "@/modules/shell";
import { api } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { OPEN, type RunDetail } from "./runsApi";

/** Co pokazujemy co ile milisekund, gdy człowiek czeka na kolejne zadanie z procesu. */
export const FOLLOW_POLL_MS = 1500;
/** Po tylu odczytach przebiegu czekającego na człowieka bez zadania dla nas uznajemy, że krok ma ktoś inny. */
export const ELSEWHERE_AFTER = 3;

/**
 * Pasek trybu procesu nad zadaniem: którego przebiegu zadania widać i wyjście do wszystkich zadań. Ośmiornica
 * obok nazwy procesu przypomina, że prowadzi człowieka przez kolejne kroki.
 */
export function FollowBar({ name, onExit }: { name: string; onExit: () => void }) {
  const t = useT();
  return (
    <div className="flex items-center gap-2 rounded-lg border border-accent/40 bg-accent/5 px-2 py-1">
      <LoginOctopus mood="happy" hue={200} still className="octo-small h-8 w-12 shrink-0" />
      <p className="min-w-0 flex-1 truncate text-sm">{t("tasks.follow.bar", { name })}</p>
      <Button variant="ghost" onClick={onExit}>
        <X size={14} aria-hidden />
        {t("tasks.follow.exit")}
      </Button>
    </div>
  );
}

/**
 * Przebieg bez zadania dla człowieka: ośmiornica czeka na kolejne zadanie (proces pracuje), mówi, że krok należy do kogoś
 * innego, albo pokazuje koniec procesu z wynikiem. Stan przebiegu odświeża się sam.
 */
export function RunWaiting({ runId, others, onExit }: { runId: string; others: number; onExit: () => void }) {
  const t = useT();
  const [run, setRun] = useState<RunDetail | null>(null);
  const [failed, setFailed] = useState(false);
  // ile kolejnych odczytów przebieg czeka na człowieka: tuż po wysłaniu zadania lista zadań jeszcze nie zna nowego
  const [human, setHuman] = useState(0);
  const finished = !!run && !OPEN.includes(run.status);
  useEffect(() => {
    if (finished) return;
    let live = true;
    const load = () =>
      api<RunDetail>(`/process-runs/${runId}`).then(
        (r) => {
          if (!live) return;
          setRun(r);
          setHuman((n) => (r.status === "waiting_human" ? n + 1 : 0));
        },
        () => live && setFailed(true),
      );
    void load();
    const timer = window.setInterval(() => void load(), FOLLOW_POLL_MS);
    return () => {
      live = false;
      window.clearInterval(timer);
    };
  }, [runId, finished]);

  if (failed && !run) return <Card><p className="text-sm text-muted">{t("tasks.follow.gone")}</p></Card>;
  // proces czeka na człowieka, a naszego zadania nie ma przez kilka odczytów: krok należy do kogoś innego
  const elsewhere = run?.status === "waiting_human" && human >= ELSEWHERE_AFTER;
  const mood: OctoMood = !run || run.status === "running" || (run.status === "waiting_human" && !elsewhere) ? "busy" : run.status === "succeeded" ? "happy" : run.status === "failed" ? "oops" : "look-down";
  const head = !run
    ? t("tasks.follow.loading")
    : run.status === "succeeded"
      ? t("tasks.follow.done", { name: run.name })
      : run.status === "failed" || run.status === "cancelled"
        ? t(`tasks.follow.${run.status}`, { name: run.name })
        : elsewhere
          ? t("tasks.follow.elsewhere")
          : run.status === "waiting_time"
            ? t("tasks.follow.later")
            : t("tasks.follow.waiting");
  return (
    <Card>
      <div role="status" aria-live="polite" className="flex flex-col items-center gap-3 py-4 text-center animate-fade-in motion-reduce:animate-none">
        <LoginOctopus mood={mood} hue={200} className="h-28 w-44" />
        <p className="text-base font-semibold">{head}</p>
        {run && OPEN.includes(run.status) && run.current_title && <p className="text-sm text-muted">{t("run.now", { step: run.current_title })}</p>}
        {run?.error && !OPEN.includes(run.status) && <p className="text-sm text-danger">{run.error}</p>}
        {run && (
          <div className="flex flex-wrap justify-center gap-2">
            <Link to={`/runs/${run.id}`} className="inline-flex items-center gap-1.5 rounded-md border border-border px-3 py-1.5 text-sm hover:bg-surface">
              {t("task.open_run")}
            </Link>
            {finished && run.process_id && (
              <Link to={`/runs/new?process=${run.process_id}`} className="inline-flex items-center gap-1.5 rounded-md border border-border px-3 py-1.5 text-sm hover:bg-surface">
                <Play size={14} aria-hidden />
                {t("tasks.follow.again")}
              </Link>
            )}
            <Button onClick={onExit}>
              <ListTodo size={14} aria-hidden />
              {others ? t("tasks.follow.back_count", { count: others }) : t("tasks.follow.back")}
            </Button>
          </div>
        )}
      </div>
    </Card>
  );
}
