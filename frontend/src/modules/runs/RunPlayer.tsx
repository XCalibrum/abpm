// SPDX-License-Identifier: LicenseRef-ABPM
import { ArrowDown, Pause, Play, SkipBack, SkipForward } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { Alert, Button, Card, Segmented } from "@/modules/design_system";
import { ProcessCanvas } from "@/modules/process_editor/ProcessCanvas";
import type { PoolOut, ProcessDetail, ProcessSpec } from "@/modules/process_editor/processApi";
import { api, humanMessage } from "@/shared/api";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import { Markdown } from "@/shared/markdown";
import { useMediaQuery } from "@/shared/useMediaQuery";
import type { StepProofResult } from "./runsApi";
import { StepProof } from "./StepProof";

export interface TimelineEvent {
  seq: number;
  step_id: string;
  title: string;
  kind: string;
  status: string;
  round: number;
  started_at: string;
  finished_at: string | null;
  duration_ms: number | null;
  output: string;
  note: string;
  proof?: StepProofResult | null;
  edge: { id: string; kind: "next" | "rework" | "error"; source: string; target: string } | null;
  run_id?: string;
  /** nazwa gałęzi, `null` = sam przebieg */
  branch?: string | null;
}
interface Timeline {
  run_id: string;
  status: string;
  started_at: string;
  finished_at: string | null;
  /** definicja procesu, jaką uruchomiono (do widoku procesu z podświetloną drogą) */
  spec?: ProcessSpec;
  events: TimelineEvent[];
}

const SPEEDS = ["0.5", "1", "2"] as const;
type Speed = (typeof SPEEDS)[number];
/** Czas pokazania jednego kroku przy prędkości 1x. */
const STEP_MS = 1400;

export const formatDuration = (ms: number | null): string => {
  if (ms === null) return "—";
  if (ms < 1000) return `${ms} ms`;
  const s = ms / 1000;
  if (s < 60) return `${s.toFixed(1).replace(".", ",")} s`;
  const m = Math.floor(s / 60);
  return `${m} min ${Math.round(s - m * 60)} s`;
};

/** Podsumowanie odtwarzanego przebiegu: czas, najdłuższy krok, poprawki, odrzucenia i błędy. */
export function summarize(events: TimelineEvent[]) {
  // czas gałęzi mieści się w czasie kroku „Rozdziel”, więc się go nie dodaje
  const total = events.reduce((n, e) => n + (e.branch ? 0 : (e.duration_ms ?? 0)), 0);
  const longest = events.reduce<TimelineEvent | null>((best, e) => ((e.duration_ms ?? -1) > (best?.duration_ms ?? -1) ? e : best), null);
  return {
    total,
    longest,
    reworks: events.filter((e) => e.edge?.kind === "rework").length,
    rejected: events.filter((e) => e.status === "rejected").length,
    errors: events.filter((e) => e.status === "failed"),
  };
}

const edgeLabelKey = (e: TimelineEvent) => (e.edge?.kind === "rework" ? "run.player.edge_rework" : e.edge?.kind === "error" ? "run.player.edge_error" : null);

const TONE: Record<string, string> = {
  done: "border-success/60",
  rejected: "border-warning/70",
  failed: "border-danger/70",
  waiting: "border-accent/50",
  running: "border-accent/50",
};

/** Równoległe pasy: jeden na przebieg i gałąź, kroki ułożone wg czasu. */
function Lanes({ events, index, onPick }: { events: TimelineEvent[]; index: number; onPick: (i: number) => void }) {
  const t = useT();
  if (!events.some((e) => e.branch)) return null;
  const start = Math.min(...events.map((e) => Date.parse(e.started_at)));
  const end = Math.max(...events.map((e) => Date.parse(e.finished_at ?? e.started_at)));
  const span = Math.max(1, end - start);
  const lanes = [null, ...new Set(events.flatMap((e) => (e.branch ? [e.branch] : [])))];
  return (
    <div role="group" aria-label={t("run.player.lanes")} className="space-y-1">
      {lanes.map((lane) => (
        <div key={lane ?? ""} className="flex items-center gap-2 text-xs">
          <span className="w-28 shrink-0 truncate text-muted">{lane ?? t("run.player.main_lane")}</span>
          <div className="relative h-5 min-w-0 flex-1 rounded bg-raised">
            {events.map((e, i) => {
              if ((e.branch ?? null) !== lane) return null;
              const left = ((Date.parse(e.started_at) - start) / span) * 100;
              // trwający krok sięga do końca osi
              const width = (((e.finished_at ? Date.parse(e.finished_at) : end) - Date.parse(e.started_at)) / span) * 100;
              return <button key={`${e.run_id}:${e.seq}`} type="button" title={e.title} aria-label={`${lane ?? t("run.player.main_lane")}: ${e.title}`} onClick={() => onPick(i)} style={{ left: `${Math.min(left, 99)}%`, width: `${Math.max(width, 1)}%` }} className={cn("absolute inset-y-0.5 rounded border bg-surface", TONE[e.status] ?? "border-border", i > index && "opacity-40", i === index && "bg-accent/30")} />;
            })}
          </div>
        </div>
      ))}
    </div>
  );
}

/** Odtwarzacz zapisanego przebiegu: kolejne kroki po drodze, którą przeszedł proces, z osią czasu i podsumowaniem. */
export function RunPlayer({ runId, processId }: { runId: string; processId?: string | null }) {
  const t = useT();
  const reduced = useMediaQuery("(prefers-reduced-motion: reduce)", false);
  const [data, setData] = useState<Timeline | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [index, setIndex] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState<Speed>("1");
  const host = useRef<HTMLDivElement>(null);
  const [pools, setPools] = useState<PoolOut[]>([]);

  useEffect(() => {
    api<Timeline>(`/process-runs/${runId}/timeline`).then(
      (d) => {
        setData(d);
        setIndex(0);
      },
      (e: unknown) => setError(humanMessage(e)),
    );
  }, [runId]);
  useEffect(() => {
    if (!processId) return;
    api<ProcessDetail>(`/processes/${processId}`).then((p) => setPools(p.pools), () => undefined);
  }, [processId]);

  const events = useMemo(() => data?.events ?? [], [data]);
  const last = events.length - 1;
  // droga do bieżącego kroku: kroki i przewody, które przebieg już przeszedł
  const trail = useMemo(() => {
    const upto = events.slice(0, index + 1);
    const steps = new Set(upto.map((e) => e.step_id));
    const kindOf = new Map((data?.spec?.steps ?? []).map((s) => [s.id, s.kind]));
    // wejścia do gałęzi i do „Połącz” łączą różne przebiegi, więc nie ma ich w zdarzeniach
    const split = (data?.spec?.edges ?? []).filter((e) => (kindOf.get(e.source) === "fork" || kindOf.get(e.target) === "join") && steps.has(e.source) && steps.has(e.target)).map((e) => e.id);
    return {
      steps,
      edges: new Set(["start", ...split, ...upto.slice(0, -1).flatMap((e) => (e.edge ? [e.edge.id] : []))]),
      current: events[index]?.step_id ?? null,
      // gałęzie pracują jednocześnie: wszystkie trwające kroki są wyróżnione
      active: new Set(upto.filter((e) => e.status === "running" || e.status === "waiting").map((e) => e.step_id)),
    };
  }, [events, index, data]);
  useEffect(() => {
    if (!playing) return;
    if (index >= last) {
      setPlaying(false);
      return;
    }
    const timer = setTimeout(() => setIndex((i) => Math.min(last, i + 1)), STEP_MS / Number(speed));
    return () => clearTimeout(timer);
  }, [playing, index, last, speed]);

  const go = useCallback((i: number) => setIndex(Math.max(0, Math.min(last, i))), [last]);
  const toggle = () => {
    if (!playing && index >= last) setIndex(0);
    setPlaying((p) => !p);
  };
  const onKey = (e: KeyboardEvent) => {
    if ((e.target as HTMLElement).tagName === "INPUT") return;
    if (e.key === " ") {
      e.preventDefault();
      toggle();
    } else if (e.key === "ArrowRight") {
      e.preventDefault();
      setPlaying(false);
      go(index + 1);
    } else if (e.key === "ArrowLeft") {
      e.preventDefault();
      setPlaying(false);
      go(index - 1);
    }
  };

  if (error) return <Alert>{error}</Alert>;
  if (!data || events.length === 0) return null;
  const current = events[index] as TimelineEvent;
  const done = index >= last && (data.status === "succeeded" || data.status === "failed" || data.status === "cancelled");
  const sum = summarize(events);

  return (
    <Card title={t("run.player.title")} collapseKey="run.player">
      {/* eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex, jsx-a11y/no-noninteractive-element-interactions -- region obsługiwany klawiaturą (spacja, strzałki) */}
      <div ref={host} role="group" aria-label={t("run.player.title")} tabIndex={0} onKeyDown={onKey} className="space-y-4 rounded-md outline-none focus-visible:ring-2 focus-visible:ring-accent">
        <div className="flex flex-wrap items-center gap-2">
          <Button aria-label={t("run.player.prev")} onClick={() => { setPlaying(false); go(index - 1); }} disabled={index === 0}>
            <SkipBack size={14} aria-hidden />
          </Button>
          <Button variant="primary" aria-label={t(playing ? "run.player.pause" : "run.player.play")} onClick={toggle}>
            {playing ? <Pause size={14} aria-hidden /> : <Play size={14} aria-hidden />}
          </Button>
          <Button aria-label={t("run.player.next")} onClick={() => { setPlaying(false); go(index + 1); }} disabled={index >= last}>
            <SkipForward size={14} aria-hidden />
          </Button>
          <Segmented<Speed> label={t("run.player.speed")} value={speed} onChange={setSpeed} options={SPEEDS.map((s) => ({ value: s, label: `${s.replace(".", ",")}x` }))} />
          <span className="ml-auto text-xs text-muted" aria-live="polite">
            {t("run.player.position", { n: index + 1, total: events.length })}
          </span>
        </div>
        <input type="range" min={0} max={last} value={index} aria-label={t("run.player.timeline")} onChange={(e) => { setPlaying(false); go(Number(e.target.value)); }} className="w-full accent-[rgb(var(--accent))]" />

        <Lanes events={events} index={index} onPick={(i) => { setPlaying(false); go(i); }} />

        {data.spec && (
          <div className="h-[420px] overflow-hidden rounded-lg border border-border" data-testid="run-process-view">
            <ProcessCanvas readOnly heightClass="h-full" processId={processId ?? runId} spec={data.spec} pools={pools} issues={[]} trail={trail} onChange={() => undefined} onOpenStep={() => undefined} onOpenPool={() => undefined} onOpenStart={() => undefined} />
          </div>
        )}

        <details open={!data.spec}>
          <summary className="cursor-pointer text-xs text-muted hover:text-text">{t("run.player.path")}</summary>
        <ol aria-label={t("run.player.path")} className="mt-2 space-y-0">
          {events.map((e, i) => {
            const reached = i <= index;
            const isCurrent = i === index;
            const label = edgeLabelKey(e);
            return (
              <li key={`${e.run_id}:${e.seq}`} aria-current={isCurrent ? "step" : undefined}>
                <button
                  type="button"
                  onClick={() => { setPlaying(false); go(i); }}
                  style={e.branch ? { marginLeft: "1.5rem", width: "calc(100% - 1.5rem)" } : undefined}
                  className={cn(
                    "flex w-full items-center gap-3 rounded-lg border bg-surface px-3 py-2 text-left text-sm transition-[opacity,box-shadow] motion-reduce:transition-none",
                    reached ? (TONE[e.status] ?? "border-border") : "border-border opacity-40",
                    isCurrent && "shadow-glow",
                  )}
                >
                  <span className="grid h-6 w-6 shrink-0 place-items-center rounded-full bg-raised text-xs tabular-nums">{i + 1}</span>
                  <span className="min-w-0 flex-1 truncate font-medium">{e.title}</span>
                  {e.branch && <span className="shrink-0 rounded-full bg-accent/10 px-2 text-xs text-accent">{e.branch}</span>}
                  {e.round > 1 && <span className="rounded-full bg-warning/15 px-2 text-xs text-warning">{t("run.player.round", { n: e.round })}</span>}
                  <span className="shrink-0 text-xs text-muted">{t(`run.player.status.${e.status}`)}</span>
                </button>
                {i < last && (
                  <div aria-hidden className="flex items-center gap-2 py-1 pl-6 text-xs text-muted">
                    <span className="relative flex h-6 w-px overflow-hidden bg-border">
                      {i < index && !reduced && <span className={cn("absolute inset-x-0 top-0 h-3 bg-accent", isCurrent || i === index - 1 ? "motion-safe:animate-pulse" : "")} />}
                      {i < index && reduced && <span className="absolute inset-0 bg-accent" />}
                    </span>
                    <ArrowDown size={12} className={cn(i < index && "text-accent")} />
                    {label && <span className={cn(e.edge?.kind === "error" ? "text-danger" : "text-warning")}>{t(label)}</span>}
                  </div>
                )}
              </li>
            );
          })}
        </ol>
        </details>

        <section aria-label={t("run.player.step_panel")} className="space-y-2 rounded-lg border border-border bg-raised p-3 text-sm">
          <h3 className="font-semibold">{current.title}</h3>
          <dl className="grid gap-x-6 gap-y-1 text-xs sm:grid-cols-3">
            {current.duration_ms !== null && <div><dt className="text-muted">{t("run.player.duration")}</dt><dd>{formatDuration(current.duration_ms)}</dd></div>}
            <div><dt className="text-muted">{t("run.player.status")}</dt><dd>{t(`run.player.status.${current.status}`)}</dd></div>
            <div><dt className="text-muted">{t("run.player.round_label")}</dt><dd>{current.round}</dd></div>
          </dl>
          {current.note && <p className="text-warning">{current.note}</p>}
          {current.output ? <Markdown text={current.output} /> : <p className="text-xs text-muted">{t("run.player.no_output")}</p>}
          <StepProof proof={current.proof} />
        </section>

        {done && (
          <section aria-label={t("run.player.summary")} className="space-y-1 rounded-lg border border-border p-3 text-sm">
            <h3 className="font-semibold">{t("run.player.summary")}</h3>
            <ul className="space-y-0.5 text-xs">
              {sum.total > 0 && <li>{t("run.player.sum_total", { time: formatDuration(sum.total) })}</li>}
              {sum.longest && sum.longest.duration_ms !== null && <li>{t("run.player.sum_longest", { title: sum.longest.title, time: formatDuration(sum.longest.duration_ms) })}</li>}
              <li>{t("run.player.sum_reworks", { n: sum.reworks })}</li>
              <li>{t("run.player.sum_rejected", { n: sum.rejected })}</li>
              {sum.errors.length > 0 && <li className="text-danger">{t("run.player.sum_errors", { steps: sum.errors.map((e) => e.title).join(", ") })}</li>}
            </ul>
          </section>
        )}
      </div>
    </Card>
  );
}
