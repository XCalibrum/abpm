// SPDX-License-Identifier: LicenseRef-ABPM
import { useMemo, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import { formatDuration } from "./duration";
import { buildAxis } from "./timelineAxis";

export interface Bar {
  key: string;
  title: string;
  status: string;
  kind: string;
  start: number;
  end: number;
  /** czas pracy na człowieka (zadanie, akceptacja, odpowiedź) */
  human: boolean;
}

/** Błąd i odrzucenie widać na suwaku, reszta kroków to tylko kreski. */
const MARKS: Record<string, string> = { rejected: "bg-warning", failed: "bg-danger" };
/** przy tylu krokach kreski zlałyby się w pas */
const MAX_TICKS = 120;

/** Przeciąganie po suwaku: myszą od razu, palcem dopiero po ruchu w bok (ruch w pionie przewija stronę). */
function useScrub(onPick: (x: number) => void) {
  const press = useRef<{ x: number; y: number; active: boolean; moved: boolean } | null>(null);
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
        const touch = e.pointerType === "touch";
        press.current = { x: e.clientX, y: e.clientY, active: !touch, moved: false };
        if (touch) return;
        e.currentTarget.setPointerCapture?.(e.pointerId);
        setDragging(true);
        onPick(e.clientX);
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
        onPick(e.clientX);
      },
      onPointerUp: (e: PointerEvent) => {
        const p = press.current;
        // dotknięcie to palec w miejscu: ruch w pionie, który nie przewinął strony, nie wybiera chwili
        if (p && !p.active && Math.hypot(e.clientX - p.x, e.clientY - p.y) < 8) onPick(p.x);
        stop();
      },
      onPointerCancel: stop,
    },
  };
}

const clamp = (v: number, lo: number, hi: number) => Math.max(lo, Math.min(hi, v));

/**
 * Suwak przebiegu: kliknięcie, przeciągnięcie i strzałki ustawiają chwilę pokazywaną na schemacie. Długie czekanie
 * jest na nim skrócone (przerywany odcinek z prawdziwym czasem w podpowiedzi).
 */
export function RunTimeline({ bars, start, end, time, selected, onMoment, onStep, onToggle, valueText }: {
  bars: Bar[];
  /** spacja: odtwórz albo zatrzymaj */
  onToggle: () => void;
  start: number;
  end: number;
  /** wybrana chwila */
  time: number;
  selected: number;
  /** wybrano chwilę na suwaku */
  onMoment: (time: number, bar: number | null) => void;
  /** przeskok klawiaturą o tyle zdarzeń (`Infinity` = na koniec) */
  onStep: (delta: number) => void;
  valueText: string;
}) {
  const t = useT();
  const axis = useMemo(() => buildAxis(bars, start, end), [bars, start, end]);
  const pct = (u: number) => (u / axis.total) * 100;
  const head = clamp(pct(axis.toUnit(time)), 0, 100);
  const track = useRef<HTMLDivElement>(null);
  const scrub = useScrub((x) => {
    const rect = track.current?.getBoundingClientRect();
    const u = (rect?.width ? clamp((x - rect.left) / rect.width, 0, 1) : 0) * axis.total;
    // prawy koniec ma być łatwy do trafienia (tam trwający przebieg wraca do „na żywo”)
    onMoment(axis.toTime(u >= axis.total * 0.988 ? axis.total : u), null);
  });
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
  const marked = bars.map((b, i) => [b, i] as const).filter(([b]) => bars.length <= MAX_TICKS || MARKS[b.status]);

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
      {...scrub.handlers}
      style={{ touchAction: "pan-y" }}
      className="cursor-pointer select-none rounded py-2 outline-none focus-visible:ring-2 focus-visible:ring-accent"
    >
      <div ref={track} className="relative h-1.5 rounded-full bg-raised">
        <span aria-hidden className="absolute inset-y-0 left-0 rounded-full bg-accent/50" style={{ width: `${head}%` }} />
        {axis.breaks.map((b) => (
          <span key={b.from} data-testid="run-break" title={formatDuration(b.ms)} className="absolute inset-y-0 border-y border-dashed border-muted bg-surface" style={{ left: `${pct(b.from)}%`, width: `${pct(b.to - b.from)}%` }} />
        ))}
        {marked.map(([b]) => (
          <span key={b.key} aria-hidden title={b.title} className={cn("absolute -inset-y-0.5 w-0.5 rounded-full", MARKS[b.status] ?? "bg-muted/60")} style={{ left: `${pct(axis.toUnit(b.start))}%` }} />
        ))}
        <span aria-hidden data-testid="run-playhead" className={cn("absolute top-1/2 h-3.5 w-3.5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-surface bg-text shadow", scrub.dragging && "scale-125")} style={{ left: `${head}%` }} />
      </div>
    </div>
  );
}
