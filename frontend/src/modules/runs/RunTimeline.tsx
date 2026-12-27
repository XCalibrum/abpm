// SPDX-License-Identifier: LicenseRef-ABPM
import { ChevronsRightLeft, Hourglass, Undo2, UserRound, X } from "lucide-react";
import { useEffect, useMemo, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import { BRANCH_COLORS, KIND_ICONS, KIND_STRIP } from "@/modules/process_editor/nodes";
import type { StepKind } from "@/modules/process_editor/processApi";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import { useTheme } from "@/shared/theme";
import { useMediaQuery } from "@/shared/useMediaQuery";
import { formatDuration } from "./duration";
import { buildAxis, buildLanes, SYSTEM_LANE, windowSize } from "./timelineAxis";

export interface Bar {
  key: string;
  title: string;
  branch: string;
  status: string;
  kind: string;
  round: number;
  start: number;
  end: number;
  /** czas pracy na człowieka (zadanie, akceptacja, odpowiedź) */
  human: boolean;
  /** krok z puli systemowej */
  system: boolean;
}

/** Stany, które są ważniejsze niż kolor rodzaju kroku (żółty jak przewód „gdy odrzucone”). */
const STATUS_FILLS: Record<string, string> = { rejected: "rgb(var(--reject))", failed: "rgb(var(--danger))" };
const STATUS_ICONS: Record<string, typeof UserRound> = { rejected: Undo2, failed: X, waiting: Hourglass };
/** Ten sam kolor co pasek i ikona kroku na schemacie. */
const fillOf = (b: Bar) => STATUS_FILLS[b.status] ?? `rgb(var(--${KIND_STRIP[b.kind as StepKind]?.slice(3) ?? "muted"}))`;
const ROW = 44;

/** Przeciąganie po pasie: myszą od razu, palcem dopiero po ruchu w bok (ruch w pionie przewija stronę). */
function useScrub(onPick: (x: number, target: Element) => void) {
  const press = useRef<{ x: number; y: number; active: boolean; moved: boolean; target: Element } | null>(null);
  const [dragging, setDragging] = useState(false);
  const stop = () => {
    press.current = null;
    setDragging(false);
  };
  return {
    dragging,
    handlers: {
      onPointerDown: (e: PointerEvent) => {
        if (e.button > 0) return;
        const target = e.target as Element;
        const touch = e.pointerType === "touch";
        press.current = { x: e.clientX, y: e.clientY, active: !touch, moved: false, target };
        if (touch) return;
        e.currentTarget.setPointerCapture?.(e.pointerId);
        setDragging(true);
        onPick(e.clientX, target);
      },
      onPointerMove: (e: PointerEvent) => {
        const p = press.current;
        if (!p) return;
        if (!p.moved) {
          // drżenie ręki to jeszcze kliknięcie, a ruch palcem w pionie to przewijanie
          const dx = Math.abs(e.clientX - p.x);
          if (dx < (p.active ? 4 : 8) || (!p.active && dx < Math.abs(e.clientY - p.y))) return;
          p.moved = p.active = true;
          e.currentTarget.setPointerCapture?.(e.pointerId);
          setDragging(true);
        }
        // w trakcie przeciągania liczy się chwila pod wskaźnikiem, nie krok, z którego się zaczęło
        onPick(e.clientX, e.currentTarget);
      },
      onPointerUp: (e: PointerEvent) => {
        const p = press.current;
        // dotknięcie to palec w miejscu: ruch w pionie, który nie przewinął strony, nie wybiera chwili
        if (p && !p.active && Math.hypot(e.clientX - p.x, e.clientY - p.y) < 8) onPick(p.x, p.target);
        stop();
      },
      onPointerCancel: stop,
    },
  };
}

function useWidth(fallback: number) {
  const ref = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(fallback);
  useEffect(() => {
    const el = ref.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const obs = new ResizeObserver(() => el.clientWidth && setWidth(el.clientWidth));
    obs.observe(el);
    return () => obs.disconnect();
  }, []);
  return [ref, width] as const;
}

const clamp = (v: number, lo: number, hi: number) => Math.max(lo, Math.min(hi, v));

/**
 * Oś czasu przebiegu jako sterownik: tor na przebieg i każdą gałąź, paski kroków z czasem trwania, a kliknięcie,
 * przeciągnięcie i strzałki ustawiają chwilę. Przy długich przebiegach tory pokazują okno wokół chwili, a nad nimi
 * jest miniatura całości.
 */
export function RunTimeline({ bars, start, end, time, selected, onMoment, onStep, onToggle, valueText, branches }: {
  bars: Bar[];
  /** kolejność gałęzi na schemacie (nazwa → numer wyjścia bramki), stąd barwa toru */
  branches: Record<string, number>;
  /** spacja: odtwórz albo zatrzymaj */
  onToggle: () => void;
  start: number;
  end: number;
  /** wybrana chwila */
  time: number;
  selected: number;
  /** wybrano chwilę na osi, `bar` = kliknięty krok */
  onMoment: (time: number, bar: number | null) => void;
  /** przeskok klawiaturą o tyle zdarzeń (`Infinity` = na koniec) */
  onStep: (delta: number) => void;
  valueText: string;
}) {
  const t = useT();
  const palette = BRANCH_COLORS[useTheme().resolved];
  const narrow = useMediaQuery("(max-width: 639px)", false);
  const [track, width] = useWidth(800);
  const axis = useMemo(() => buildAxis(bars, start, end), [bars, start, end]);
  const lanes = useMemo(() => buildLanes(bars), [bars]);
  const size = useMemo(() => windowSize(axis, bars, width, narrow ? 30 : 44), [axis, bars, width, narrow]);
  const windowed = size < axis.total;
  const unit = axis.toUnit(time);
  const centered = clamp(unit - size / 2, 0, axis.total - size);
  // okno stoi w miejscu, dopóki wybrana chwila jest w nim widoczna
  const [anchor, setAnchor] = useState(centered);
  const inside = unit >= anchor && unit <= anchor + size && anchor + size <= axis.total + 0.001;
  const from = !windowed ? 0 : inside ? anchor : centered;
  useEffect(() => setAnchor(from), [from]);
  const span = windowed ? size : axis.total;
  const pct = (u: number) => ((u - from) / span) * 100;

  // prawy koniec osi ma być łatwy do trafienia (tam trwający przebieg wraca do „na żywo”)
  const snap = (u: number) => (u >= axis.total - span * 0.012 ? axis.total : u);

  const main = useScrub((x, target) => {
    const rect = track.current?.getBoundingClientRect();
    const hit = target.closest("[data-bar]");
    const bar = hit ? Number(hit.getAttribute("data-bar")) : null;
    const u = from + (rect?.width ? clamp((x - rect.left) / rect.width, 0, 1) : 0) * span;
    const at = axis.toTime(snap(u));
    if (bar === null) return onMoment(at, null);
    const b = bars[bar]!;
    onMoment(rect?.width ? clamp(at, b.start, Math.max(b.start, b.end - 1)) : b.start, bar);
  });
  const overviewRef = useRef<HTMLDivElement>(null);
  const overview = useScrub((x) => {
    const rect = overviewRef.current?.getBoundingClientRect();
    const u = (rect?.width ? clamp((x - rect.left) / rect.width, 0, 1) : 0) * axis.total;
    setAnchor(clamp(u - size / 2, 0, axis.total - size));
    onMoment(axis.toTime(snap(u)), null);
  });

  const visible = (i: number) => axis.toUnit(bars[i]!.end) >= from && axis.toUnit(bars[i]!.start) <= from + span;
  const shown = windowed && lanes.length > 8 ? lanes.filter((l) => l.items.some((x) => visible(x.index))) : lanes;

  // strzałkami można wyjść poza widoczne tory: przewija się sam pas torów, nie cała strona
  const scroller = useRef<HTMLDivElement>(null);
  const selectedKey = bars[selected]?.key;
  useEffect(() => {
    const box = scroller.current;
    const el = box?.querySelector<HTMLElement>("[data-selected]");
    if (!box || !el || box.scrollHeight <= box.clientHeight) return;
    const b = box.getBoundingClientRect();
    const r = el.getBoundingClientRect();
    if (r.top < b.top) box.scrollTop -= b.top - r.top + 8;
    else if (r.bottom > b.bottom) box.scrollTop += r.bottom - b.bottom + 8;
  }, [selectedKey]);

  const named = lanes.filter((l) => l.name && l.name !== SYSTEM_LANE);
  const laneColor = (name: string) => (name && name !== SYSTEM_LANE ? palette[(branches[name] ?? named.findIndex((l) => l.name === name)) % palette.length]! : "rgb(var(--muted))");

  const onKey = (e: KeyboardEvent) => {
    if (e.key === " ") {
      e.preventDefault();
      return onToggle();
    }
    const delta = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1, PageUp: 10, PageDown: -10, End: Infinity, Home: -Infinity }[e.key];
    if (delta === undefined) return;
    e.preventDefault();
    onStep(delta);
  };

  // podpisy skrótów nie mogą na siebie nachodzić, największy ma pierwszeństwo
  const breaks = axis.breaks.filter((b) => b.to > from && b.from < from + span);
  const labels = [...breaks]
    .sort((a, b) => b.ms - a.ms)
    .reduce<typeof breaks>((kept, b) => (kept.every((k) => (Math.abs(pct(k.from + k.to) - pct(b.from + b.to)) / 200) * width > 74) ? [...kept, b] : kept), []);
  // godziny na końcach osi, z datą dopiero wtedy, gdy przebieg trwa dłużej niż dobę
  const long = end - start >= 86_400_000;
  const clock = (ms: number) => new Date(ms).toLocaleString(undefined, { ...(long ? { day: "2-digit", month: "2-digit" } : { second: "2-digit" }), hour: "2-digit", minute: "2-digit" });
  const overviewRow = Math.max(1.5, Math.min(10, 48 / lanes.length));
  const headX = clamp(pct(unit), 0, 100);

  return (
    <div
      role="slider"
      tabIndex={0}
      aria-label={t("run.player.timeline")}
      aria-valuemin={1}
      aria-valuemax={bars.length}
      aria-valuenow={selected + 1}
      aria-valuetext={valueText}
      onKeyDown={onKey}
      className="select-none rounded-lg outline-none focus-visible:ring-2 focus-visible:ring-accent"
    >
      {windowed && (
        <div ref={overviewRef} data-testid="run-overview" title={t("run.player.overview")} {...overview.handlers} style={{ touchAction: "pan-y" }} className="mb-2 cursor-pointer rounded-md bg-raised py-1">
          <svg aria-hidden viewBox={`0 0 ${axis.total} ${lanes.length * overviewRow}`} preserveAspectRatio="none" className="block w-full" style={{ height: Math.max(20, lanes.length * overviewRow) }}>
            {lanes.map((lane, row) =>
              lane.items.map(({ index }) => {
                const b = bars[index]!;
                const x = axis.toUnit(b.start);
                // błędy i odrzucenia mają być widać także w gęstej miniaturze
                const least = axis.total / (b.status === "failed" || b.status === "rejected" ? 250 : 700);
                return <rect key={b.key} x={x} y={row * overviewRow + overviewRow * 0.15} width={Math.max(axis.toUnit(b.end) - x, least)} height={overviewRow * 0.7} fill={fillOf(b)} className={cn(b.kind === "fork" && "opacity-30")} />;
              }),
            )}
            <rect x={from} y={0} width={span} height={lanes.length * overviewRow} className="fill-accent/10 stroke-accent" strokeWidth={1.5} vectorEffect="non-scaling-stroke" />
            <line x1={unit} x2={unit} y1={0} y2={lanes.length * overviewRow} className="stroke-text" strokeWidth={2} vectorEffect="non-scaling-stroke" />
          </svg>
        </div>
      )}
      <div {...main.handlers} style={{ touchAction: "pan-y" }} className="cursor-pointer">
        {/* linijka: podpisy skróconego czekania i uchwyt wybranej chwili */}
        <div className="flex">
          <div className="hidden w-32 shrink-0 sm:block" />
          <div className="relative h-6 min-w-0 flex-1">
            {labels.map((b) => (
              <span key={b.from} title={t("run.player.shortened", { time: formatDuration(b.ms) })} style={{ left: `${clamp(pct((b.from + b.to) / 2), 5, 95)}%` }} className="absolute top-0 flex -translate-x-1/2 items-center gap-0.5 whitespace-nowrap rounded bg-raised px-1 text-[11px] tabular-nums text-muted">
                <ChevronsRightLeft size={10} aria-hidden />
                {formatDuration(b.ms)}
              </span>
            ))}
            <span aria-hidden style={{ left: `${headX}%` }} className={cn("absolute bottom-0 h-3.5 w-3.5 -translate-x-1/2 rounded-full border-2 border-surface bg-text shadow", main.dragging && "scale-125")} />
          </div>
        </div>
        <div ref={scroller} className="max-h-[27rem] overflow-y-auto overflow-x-hidden">
          <div className="relative">
            <div aria-hidden className="pointer-events-none absolute inset-y-0 left-0 right-0 overflow-hidden sm:left-32">
              {breaks.map((b) => (
                <span key={b.from} data-testid="run-break" style={{ left: `${pct((b.from + b.to) / 2)}%` }} className="absolute inset-y-0 border-l border-dashed border-muted/40" />
              ))}
            </div>
            <div role="group" aria-label={t("run.player.lanes")} className="relative">
              {shown.map((lane) => {
                const name = lane.name === SYSTEM_LANE ? t("process.pool.system") : lane.name || t("run.player.main_lane");
                return (
                  <div key={lane.name} data-lane={lane.name} className="flex flex-col border-t border-border/60 sm:flex-row">
                    <div title={name} className="flex min-w-0 items-center gap-1.5 pt-1 text-xs font-medium sm:w-32 sm:shrink-0 sm:self-center sm:pr-2 sm:pt-0 sm:text-sm">
                      <span aria-hidden className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ backgroundColor: laneColor(lane.name) }} />
                      <span className="truncate">{name}</span>
                    </div>
                    <div className="relative min-w-0 overflow-hidden sm:flex-1" style={{ height: lane.rows * ROW }}>
                      {lane.items
                        .filter((x) => visible(x.index))
                        .map(({ index, row }) => {
                          const b = bars[index]!;
                          const left = pct(axis.toUnit(b.start));
                          const wide = pct(axis.toUnit(b.end)) - left;
                          // podpis zostaje widoczny, gdy początek paska wyszedł poza okno
                          const cutLeft = Math.max(0, -left);
                          const px = (Math.min(wide - cutLeft, 100) / 100) * width;
                          const took = formatDuration(b.end - b.start);
                          const open = b.status === "running" || b.status === "waiting";
                          const fork = b.kind === "fork";
                          const Icon = STATUS_ICONS[b.status] ?? (b.human ? UserRound : KIND_ICONS[b.kind as StepKind]);
                          return (
                            <div
                              key={b.key}
                              data-bar={index}
                              data-selected={index === selected ? "" : undefined}
                              title={`${b.title} · ${took}`}
                              style={{ left: `${left}%`, width: `${wide}%`, minWidth: 6, top: row * ROW + 4, height: ROW - 8, backgroundColor: fork ? undefined : fillOf(b), borderColor: fork ? fillOf(b) : undefined }}
                              className={cn(
                                "absolute overflow-hidden rounded-md transition-opacity motion-reduce:transition-none",
                                fork ? "border-2 text-text" : b.status === "rejected" ? "text-[#2b1d00]" : "text-surface",
                                // cienka przerwa między sąsiednimi krokami
                                !fork && "border-r-2 border-surface",
                                b.start > time && "opacity-40",
                                index === selected && "z-10 outline outline-[3px] -outline-offset-[3px] outline-text",
                              )}
                            >
                              {px >= 36 && (
                                <span className="flex h-full items-center gap-1.5 whitespace-nowrap px-2" style={{ marginLeft: `${(cutLeft / wide) * 100}%`, width: px }}>
                                  {Icon && px >= 56 && <Icon size={14} aria-hidden className="shrink-0" />}
                                  <span className="flex min-w-0 flex-col leading-tight">
                                    <span className="truncate text-[13px] font-semibold">{b.title}</span>
                                    {px >= 64 && <span className="truncate text-[11px] tabular-nums opacity-90">{took}</span>}
                                  </span>
                                  {b.round > 1 && <span className="ml-auto shrink-0 text-xs font-semibold">×{b.round}</span>}
                                </span>
                              )}
                              {open && !fork && <span aria-hidden className={cn("absolute right-1.5 top-1.5 h-2 w-2 rounded-full bg-current motion-safe:animate-ping", px < 36 && "hidden")} />}
                            </div>
                          );
                        })}
                    </div>
                  </div>
                );
              })}
            </div>
            <div aria-hidden className="pointer-events-none absolute inset-y-0 left-0 right-0 z-20 overflow-hidden sm:left-32">
              <span data-testid="run-playhead" style={{ left: `min(${headX}%, calc(100% - 3px))` }} className="absolute inset-y-0 w-[3px] rounded-full bg-text ring-1 ring-surface" />
            </div>
          </div>
        </div>
      </div>
      {/* oś pozioma: miara szerokości torów i granice widocznego czasu */}
      <div className="flex">
        <div className="hidden w-32 shrink-0 sm:block" />
        <div ref={track} className="flex min-w-0 flex-1 justify-between border-t border-border pt-0.5 text-[11px] tabular-nums text-muted">
          <span>{clock(axis.toTime(from))}</span>
          <span>{clock(axis.toTime(from + span))}</span>
        </div>
      </div>
    </div>
  );
}
