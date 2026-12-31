// SPDX-License-Identifier: LicenseRef-ABPM
import { Pause, Play } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Alert, Card } from "@/modules/design_system";
import { ProcessCanvas } from "@/modules/process_editor/ProcessCanvas";
import type { LineState } from "@/modules/process_editor/checkpoints";
import { type PoolOut, type ProcessDetail, type ProcessSpec } from "@/modules/process_editor/processApi";
import { api, humanMessage } from "@/shared/api";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import { Markdown } from "@/shared/markdown";
import { formatDuration } from "./duration";
import { formatTime } from "./runsFormat";
import { OPEN, POLL_MS, type RunStatus } from "./runsApi";
import { RunTimeline, type Bar } from "./RunTimeline";
import { runTiming } from "./runTiming";
import { buildAxis } from "./timelineAxis";
import { mergeTimeline } from "./timelineMerge";

export { formatDuration };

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
  edge: { id: string; kind: "next" | "rework" | "error"; source: string; target: string } | null;
  run_id?: string;
  /** punkt kontrolny, po którym zmieniły się dane */
  corrected?: boolean;
  /** nazwa gałęzi, `null` = sam przebieg */
  branch?: string | null;
  /** ustalone: następna odpowiedź z samymi zmianami go nie powtórzy */
  final?: boolean;
  /** model i wykonawca kroku agenta */
  model?: string | null;
  runtime?: string | null;
}
interface Timeline {
  run_id: string;
  status: string;
  started_at: string;
  finished_at: string | null;
  /** definicja procesu, jaką uruchomiono (do widoku procesu z podświetloną drogą) */
  spec?: ProcessSpec;
  events: TimelineEvent[];
  /** punkty kontrolne, przed którymi gałęzie czekają na pozostałe */
  waiting_at?: string[];
  /** znacznik do pobrania samych zmian (`?since=`), `delta` = odpowiedź ma tylko je */
  cursor?: string;
  delta?: boolean;
}

/** Podsumowanie przebiegu: czas, najdłuższy krok, poprawki, odrzucenia i błędy. */
export function summarize(events: TimelineEvent[]) {
  // czas gałęzi mieści się w czasie kroku „Rozdziel”, więc się go nie dodaje
  const total = events.reduce((n, e) => n + (e.branch ? 0 : (e.duration_ms ?? 0)), 0);
  const longest = events.reduce<TimelineEvent | null>((best, e) => (e.kind !== "fork" && (e.duration_ms ?? -1) > (best?.duration_ms ?? -1) ? e : best), null);
  return {
    total,
    longest,
    reworks: events.filter((e) => e.edge?.kind === "rework").length,
    rejected: events.filter((e) => e.status === "rejected").length,
    errors: events.filter((e) => e.status === "failed"),
  };
}

const edgeLabelKey = (e: TimelineEvent) => (e.edge?.kind === "rework" ? "run.player.edge_rework" : e.edge?.kind === "error" ? "run.player.edge_error" : null);
const eventKey = (e: TimelineEvent) => `${e.run_id}:${e.seq}`;
const isOpen = (status: string | undefined) => OPEN.includes(status as RunStatus);
const isWorking = (e: TimelineEvent) => e.status === "running" || e.status === "waiting";

/** Stan linii punktu kontrolnego z jego zdarzenia; `ongoing`: w wybranej chwili jeszcze trwa. */
export function lineState(e: Pick<TimelineEvent, "status" | "corrected">, ongoing: boolean): LineState {
  if (ongoing) return e.status === "waiting" ? "human" : "checking";
  if (e.status === "rejected") return "rejected";
  if (e.status === "failed") return "failed";
  if (e.status === "waiting") return "human";
  if (e.status === "running") return "checking";
  return e.corrected ? "corrected" : "passed";
}

const DOT: Record<string, string> = { done: "bg-success", rejected: "bg-warning", failed: "bg-danger", waiting: "bg-accent", running: "bg-accent" };
const PAGE = 50;
/** Odtwarzanie: całość trwa zależnie od liczby kroków, a klatka co tyle milisekund. */
const TICK_MS = 50;
const playMs = (steps: number) => Math.max(6000, Math.min(40_000, steps * 1200));

/** Droga przebiegu jako lista (stronami), do czytania bez osi. */
function PathList({ events, selected, onPick, open, onOpen, reveal }: { events: TimelineEvent[]; selected: number; onPick: (i: number) => void; open: boolean; onOpen: (open: boolean) => void; /** rośnie po kliknięciu bloczka: lista wraca na stronę wybranego */ reveal: number }) {
  const t = useT();
  const [page, setPage] = useState<number | null>(null);
  useEffect(() => setPage(null), [reveal]);
  const shown = page ?? Math.floor(selected / PAGE);
  const pages = Math.ceil(events.length / PAGE);
  return (
    <details open={open} onToggle={(e) => onOpen(e.currentTarget.open)}>
      <summary className="cursor-pointer text-xs text-muted hover:text-text">{t("run.player.path")}</summary>
      {open && (
        <div className="mt-2 space-y-1">
          <ol aria-label={t("run.player.path")} className="space-y-1">
            {events.slice(shown * PAGE, (shown + 1) * PAGE).map((e, k) => {
              const i = shown * PAGE + k;
              const label = edgeLabelKey(e);
              return (
                <li key={eventKey(e)} aria-current={i === selected ? "step" : undefined}>
                  <button type="button" onClick={() => onPick(i)} className={cn("flex w-full items-center gap-3 rounded-lg border border-border bg-surface px-3 py-1.5 text-left text-sm hover:border-accent/60", i === selected && "border-accent bg-accent/10 shadow-glow")}>
                    <span className={cn("h-2 w-2 shrink-0 rounded-full", DOT[e.status] ?? "bg-muted")} />
                    <span className="min-w-0 flex-1 truncate">{e.title}</span>
                    {e.branch && <span className="max-w-[40%] shrink-0 truncate rounded-full bg-accent/10 px-2 text-xs text-accent">{e.branch}</span>}
                    {e.round > 1 && <span className="shrink-0 rounded-full bg-warning/15 px-2 text-xs text-warning">{t("run.player.round", { n: e.round })}</span>}
                    {label && <span className={cn("shrink-0 text-xs", e.edge?.kind === "error" ? "text-danger" : "text-warning")}>{t(label)}</span>}
                    <span className="shrink-0 text-xs text-muted">{t(`run.player.status.${e.status}`)}</span>
                  </button>
                </li>
              );
            })}
          </ol>
          {pages > 1 && (
            <div className="flex items-center justify-between text-xs text-muted">
              <button type="button" className="link disabled:opacity-40" disabled={shown === 0} onClick={() => setPage(shown - 1)}>
                {t("run.player.page_prev")}
              </button>
              <span>{t("run.player.page", { n: shown + 1, total: pages })}</span>
              <button type="button" className="link disabled:opacity-40" disabled={shown >= pages - 1} onClick={() => setPage(shown + 1)}>
                {t("run.player.page_next")}
              </button>
            </div>
          )}
        </div>
      )}
    </details>
  );
}

/**
 * Przebieg w czasie: suwak ustawia chwilę, a schemat procesu pokazuje stan w tej chwili (wszystkie trwające kroki
 * naraz), czasy kroków i przerw oraz modele pul. Trwający przebieg dopisuje się sam, dopóki nie cofnie się chwili.
 */
export function RunPlayer({ runId, processId, status }: { runId: string; processId?: string | null; status?: string }) {
  const t = useT();
  const [data, setData] = useState<Timeline | null>(null);
  const [error, setError] = useState<string | null>(null);
  /** wybrana chwila, `null` = koniec (dla trwającego: na żywo) */
  const [moment, setMoment] = useState<{ key: string; time: number } | null>(null);
  const [now, setNow] = useState(() => Date.now());
  const [pools, setPools] = useState<PoolOut[]>([]);
  const open = isOpen(data?.status);
  const poll = open || isOpen(status);

  const [playing, setPlaying] = useState(false);
  const [pathOpen, setPathOpen] = useState(false);
  const [reveal, setReveal] = useState(0);
  useEffect(() => {
    setMoment(null);
    setPlaying(false);
  }, [runId]);
  /** ostatnio złożona oś: do niej doklejają się zmiany */
  const held = useRef<Timeline | null>(null);
  useEffect(() => {
    let alive = true;
    const load = () => {
      const before = held.current?.run_id === runId ? held.current : null;
      const since = before?.cursor ? `?since=${before.cursor}` : "";
      return api<Timeline>(`/process-runs/${runId}/timeline${since}`).then(
        (d) => {
          if (!alive) return;
          held.current = mergeTimeline(before, d);
          setData(held.current);
          setError(null);
          setNow(Date.now());
        },
        (e: unknown) => alive && setError(humanMessage(e)),
      );
    };
    void load();
    const timer = poll ? setInterval(() => void load(), POLL_MS) : undefined;
    return () => {
      alive = false;
      clearInterval(timer);
    };
  }, [runId, status, poll]);
  useEffect(() => {
    if (!open) return;
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [open]);
  useEffect(() => {
    if (!processId) return;
    api<ProcessDetail>(`/processes/${processId}`).then((p) => setPools(p.pools), () => undefined);
  }, [processId]);

  const events = useMemo(() => data?.events ?? [], [data]);
  const { bars, start, end } = useMemo(() => {
    const approvals = new Set((data?.spec?.steps ?? []).filter((s) => s.approval).map((s) => s.id));
    const stamps = events.flatMap((e) => [Date.parse(e.started_at), Date.parse(e.finished_at ?? e.started_at)]);
    const latest = Math.max(...stamps, 0);
    // trwający krok sięga „teraz” (zegar przeglądarki może się spóźniać), przerwany do końca przebiegu
    const edge = open ? Math.max(now, latest) : Math.max(Date.parse(data?.finished_at ?? "") || 0, latest);
    const list: Bar[] = events.map((e) => ({
      key: eventKey(e),
      title: e.title,
      status: e.status,
      kind: e.kind,
      start: Date.parse(e.started_at),
      end: e.finished_at ? Date.parse(e.finished_at) : edge,
      human: e.kind === "manual" || e.status === "waiting" && e.kind !== "fork" || approvals.has(e.step_id),
    }));
    return { bars: list, start: Math.min(...list.map((b) => b.start)), end: edge };
  }, [events, data, open, now]);

  const last = events.length - 1;
  const automatic = useMemo(() => {
    const find = (test: (e: TimelineEvent) => boolean) => {
      for (let i = events.length - 1; i >= 0; i--) if (test(events[i]!)) return i;
      return -1;
    };
    const wanted = open ? find((e) => isWorking(e) && e.kind !== "fork") : data?.status === "failed" ? find((e) => e.status === "failed") : -1;
    return wanted >= 0 ? wanted : last;
  }, [events, open, data, last]);
  const picked = moment ? events.findIndex((e) => eventKey(e) === moment.key) : -1;
  const index = picked >= 0 ? picked : automatic;
  const time = picked >= 0 ? moment!.time : end;
  const live = open && picked < 0;

  // co trwa i co już przebieg przeszedł w wybranej chwili
  const unfinishedAt = (i: number) => bars[i]!.start <= time && (bars[i]!.end > time || !events[i]!.finished_at);
  const running = events.map((_, i) => i).filter(unfinishedAt);
  const reached = events.map((_, i) => i).filter((i) => bars[i]!.start <= time || i === index);
  const walked = reached.filter((i) => events[i]!.finished_at && bars[i]!.end <= time).flatMap((i) => (events[i]!.edge ? [events[i]!.edge!] : []));
  const stepIds = [...new Set(reached.map((i) => events[i]!.step_id))];
  const activeIds = [...new Set(running.map((i) => events[i]!.step_id))];
  const current = events[index];
  // smuga leci przewodem, którym przebieg wszedł w kroki tej chwili (bez trwających: w wybrany krok)
  const flight = (running.length ? running : current ? [index] : []).flatMap((i) => {
    const step = events[i]!.step_id;
    for (let k = i - 1; k >= 0; k--) if (events[k]!.finished_at && events[k]!.edge?.target === step) return [events[k]!.edge!.id];
    if (data?.spec?.start === step) return ["start"];
    // wejście do gałęzi i do „Połącz” nie ma zdarzenia
    return (data?.spec?.edges ?? []).filter((e) => e.target === step && reached.some((k) => events[k]!.step_id === e.source)).map((e) => e.id);
  });
  // schemat przelicza się tylko, gdy zmienił się obraz, a nie co sekundę zegara
  const trailKey = JSON.stringify([stepIds, walked.map((e) => e.id), current?.step_id ?? null, activeIds, [...new Set(flight)]]);
  const trail = useMemo(() => {
    const [steps, edges, at, active, flying] = JSON.parse(trailKey) as [string[], string[], string | null, string[], string[]];
    const done = new Set(steps);
    const kindOf = new Map((data?.spec?.steps ?? []).map((s) => [s.id, s.kind]));
    // wejścia do gałęzi i do „Połącz” łączą różne przebiegi, więc nie ma ich w zdarzeniach
    const split = (data?.spec?.edges ?? []).filter((e) => (kindOf.get(e.source) === "fork" || kindOf.get(e.target) === "join") && done.has(e.source) && done.has(e.target)).map((e) => e.id);
    return { steps: done, edges: new Set(["start", ...split, ...edges]), current: at, active: new Set(active), flight: new Set(flying) };
  }, [trailKey, data]);

  // linie punktów kontrolnych w wybranej chwili: ostatnie sprawdzenie, a na żywo także czekanie na gałęzie
  const marksKey = JSON.stringify([
    ...(live ? (data?.waiting_at ?? []).map((id) => [id, "waiting"]) : []),
    ...reached.filter((i) => events[i]!.kind === "checkpoint").map((i) => [events[i]!.step_id, lineState(events[i]!, running.includes(i))]),
  ]);
  const marks = useMemo(() => Object.fromEntries(JSON.parse(marksKey) as [string, LineState][]), [marksKey]);

  // czasy narastają razem z wybraną chwilą, a schemat przelicza się tylko, gdy zmienił się któryś podpis
  const timingKey = JSON.stringify(runTiming(data?.spec, events, bars, time));
  const timing = useMemo(
    () => ({ ...(JSON.parse(timingKey) as ReturnType<typeof runTiming>), format: formatDuration, waited: (ms: number) => t("run.player.waited", { time: formatDuration(ms) }) }),
    [timingKey, t],
  );

  const goTo = useCallback((i: number) => {
    setPlaying(false);
    setMoment({ key: bars[i]!.key, time: bars[i]!.start });
  }, [bars]);
  /** klik w bloczek: jego ostatnie miejsce w drodze, a kolejne kliki przechodzą po wcześniejszych rundach */
  const pickStep = (stepId: string) => {
    const at = events.map((_, i) => i).filter((i) => events[i]!.step_id === stepId);
    if (!at.length) return;
    const before = events[index]?.step_id === stepId ? at.filter((i) => i < index).pop() : undefined;
    goTo(before ?? at[at.length - 1]!);
    setPathOpen(true);
    setReveal((n) => n + 1);
  };
  const onStep = (delta: number) => {
    setPlaying(false);
    if (delta > 0 && (index === last || delta === Infinity)) return setMoment(null);
    goTo(Math.max(0, Math.min(last, index + delta)));
  };
  /** krok pokazywany dla chwili: ostatni zaczęty z trwających, a w przerwie ostatni zaczęty */
  const barAt = (at: number) => {
    let going = -1;
    let begun = 0;
    bars.forEach((b, k) => {
      if (b.start > at) return;
      begun = k;
      if (b.end > at && b.kind !== "fork") going = k;
    });
    return going >= 0 ? going : begun;
  };
  const onMoment = (at: number, bar: number | null) => {
    setPlaying(false);
    if (bar === null && at >= end) return setMoment(null);
    setMoment({ key: bars[bar ?? barAt(at)]!.key, time: at });
  };

  // odtwarzanie przesuwa chwilę po osi, więc skrócone czekanie mija szybko
  const playhead = useRef(0);
  const frame = useRef<() => void>(() => undefined);
  frame.current = () => {
    const axis = buildAxis(bars, start, end);
    playhead.current += (axis.total * TICK_MS) / playMs(bars.length);
    if (playhead.current >= axis.total) {
      setPlaying(false);
      return setMoment(null);
    }
    const at = axis.toTime(playhead.current);
    setMoment({ key: bars[barAt(at)]!.key, time: at });
  };
  useEffect(() => {
    if (!playing) return;
    const timer = setInterval(() => frame.current(), TICK_MS);
    return () => clearInterval(timer);
  }, [playing]);
  const toggle = () => {
    if (playing) return setPlaying(false);
    // z końca odtwarza od początku, z wybranej chwili dalej
    const from = picked >= 0 && time < end ? time : start;
    playhead.current = buildAxis(bars, start, end).toUnit(from);
    setMoment({ key: bars[barAt(from)]!.key, time: from });
    setPlaying(true);
  };

  // inny krok: kolumna z tekstem wraca na górę, żeby było widać jego początek
  const side = useRef<HTMLDivElement>(null);
  const shownKey = current ? eventKey(current) : null;
  useEffect(() => {
    if (side.current) side.current.scrollTop = 0;
  }, [shownKey]);

  if (error && !data) return <Alert>{error}</Alert>;
  if (!data || !current) return null;
  const finished = data.status === "succeeded" || data.status === "failed" || data.status === "cancelled";
  const sum = summarize(events);
  const position = t("run.player.position", { n: index + 1, total: events.length });
  const together = running.filter((i) => events[i]!.kind !== "fork");
  const took = current.duration_ms ?? bars[index]!.end - bars[index]!.start;

  return (
    <Card title={t("run.player.title")} collapseKey="run.player">
      <div className="space-y-3">
        <div className="flex items-center gap-3">
          <button type="button" aria-label={t(playing ? "run.player.pause" : "run.player.play")} title={t(playing ? "run.player.pause" : "run.player.play")} onClick={toggle} className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-accent text-surface shadow hover:opacity-90">
            {playing ? <Pause size={18} aria-hidden fill="currentColor" /> : <Play size={18} aria-hidden fill="currentColor" className="ml-0.5" />}
          </button>
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs">
              <span className="text-sm font-medium tabular-nums">{formatTime(new Date(time).toISOString())}</span>
              <span className="tabular-nums text-muted">{t("run.player.since_start", { time: formatDuration(Math.max(0, time - start)) })}</span>
              <span className="text-muted">{position}</span>
              {open && (
                <span className="ml-auto">
                  {live ? (
                    <span className="flex items-center gap-1.5 font-medium text-accent">
                      <span aria-hidden className="h-2 w-2 rounded-full bg-accent motion-safe:animate-pulse" />
                      {t("run.player.live")}
                    </span>
                  ) : (
                    <button type="button" className="link" onClick={() => { setPlaying(false); setMoment(null); }}>
                      {t("run.player.go_live")}
                    </button>
                  )}
                </span>
              )}
            </div>
            <RunTimeline bars={bars} start={start} end={end} time={time} selected={index} onToggle={toggle} onMoment={onMoment} onStep={onStep} valueText={`${position}: ${current.title}`} />
          </div>
        </div>

        {together.length > 1 && (
          <div role="group" aria-label={t("run.player.together")} className="flex flex-wrap items-center gap-1.5 text-xs">
            <span className="text-muted">{t("run.player.together")}:</span>
            {together.slice(0, 12).map((i) => (
              <button key={bars[i]!.key} type="button" aria-pressed={i === index} onClick={() => { setPlaying(false); setMoment({ key: bars[i]!.key, time }); }} className={cn("max-w-full truncate rounded-full border px-2 py-0.5", i === index ? "border-accent bg-accent/15" : "border-border hover:border-accent/60")}>
                {events[i]!.branch ? `${events[i]!.branch}: ${events[i]!.title}` : events[i]!.title}
              </button>
            ))}
            {together.length > 12 && <span className="text-muted">+{together.length - 12}</span>}
          </div>
        )}

        {/* na szerszym ekranie schemat po lewej, a tekst po prawej, w wysokości schematu i z własnym przewijaniem */}
        <div className={cn("grid grid-cols-1 gap-3", data.spec && "lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]")}>
          {data.spec && (
            <div className="h-[70dvh] min-h-[420px] overflow-hidden rounded-lg border border-border" data-testid="run-process-view">
              <ProcessCanvas readOnly follow={open || moment !== null} heightClass="h-full" processId={processId ?? runId} spec={data.spec} pools={pools} issues={[]} trail={trail} marks={marks} timing={timing} onChange={() => undefined} onOpenStep={pickStep} onOpenPool={() => undefined} onOpenStart={() => undefined} />
            </div>
          )}

          <div className={cn("min-w-0", data.spec && "lg:relative")}>
            <div ref={side} data-testid="run-step-side" className={cn("space-y-3", data.spec && "lg:absolute lg:inset-0 lg:overflow-y-auto lg:overflow-x-hidden")}>
              <section aria-label={t("run.player.step_panel")} className="space-y-2 rounded-lg border border-border bg-raised p-3 text-sm">
                <h3 className="font-semibold">{current.title}</h3>
                <dl className="grid grid-cols-2 gap-x-6 gap-y-1 text-xs 2xl:grid-cols-4">
                  <div><dt className="text-muted">{t("run.player.duration")}</dt><dd>{formatDuration(took)}</dd></div>
                  <div><dt className="text-muted">{t("run.player.status")}</dt><dd>{t(`run.player.status.${current.status}`)}</dd></div>
                  <div><dt className="text-muted">{t("run.player.round_label")}</dt><dd>{current.round}</dd></div>
                  {current.branch && <div className="min-w-0"><dt className="text-muted">{t("run.player.branch")}</dt><dd className="truncate">{current.branch}</dd></div>}
                </dl>
                {current.note && <p className="text-warning">{current.note}</p>}
                {current.output ? <Markdown text={current.output} /> : <p className="text-xs text-muted">{t("run.player.no_output")}</p>}
              </section>

              <PathList events={events} selected={index} onPick={goTo} open={pathOpen} onOpen={setPathOpen} reveal={reveal} />

              {finished && (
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
          </div>
        </div>
      </div>
    </Card>
  );
}
