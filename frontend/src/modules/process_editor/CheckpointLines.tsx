// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Linie punktów kontrolnych na kanwie: jeden węzeł na cały schemat, nad przewodami i pod krokami. Sama linia nie łapie
 * wskaźnika (przewody i „+” pod nią działają dalej), łapie go tylko etykieta: otwiera ustawienia, przeciąga linię,
 * strzałki ją przesuwają. Kółka na linii pokazują, gdzie przecina drogi procesu.
 */
import type { Node, NodeProps } from "@xyflow/react";
import { Check, GripVertical, ShieldAlert, ShieldCheck, Trash2 } from "lucide-react";
import { memo, type KeyboardEvent, type PointerEvent } from "react";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import type { LineState } from "./checkpoints";
import type { LinePlace } from "./layout";

export interface LineItem extends LinePlace {
  title: string;
  state?: LineState;
}

export interface LineHandlers {
  open?: (id: string) => void;
  remove?: (id: string) => void;
  /** chwycenie etykiety wskaźnikiem (przeciągnięcie albo zwykły klik) */
  press?: (id: string, e: PointerEvent) => void;
  /** strzałki na etykiecie: -1 w górę, 1 w dół */
  nudge?: (id: string, step: -1 | 1) => void;
}

export interface LinesData extends Record<string, unknown> {
  width: number;
  height: number;
  lines: LineItem[];
  /** miejsce, w którym stanie przeciągana linia */
  ghost: { y: number; x1: number; x2: number } | null;
  /** linia przeciągana (przygaszona na starym miejscu) */
  moving: string | null;
  editable: boolean;
  /** układ poziomy: linie stoją pionowo */
  horizontal?: boolean;
  handlers: LineHandlers;
}

export type LinesCanvasNode = Node<LinesData, "lines">;

const COLORS: Record<LineState, string> = {
  ahead: "--muted",
  waiting: "--warning",
  checking: "--accent",
  human: "--warning",
  passed: "--success",
  corrected: "--success",
  rejected: "--danger",
  failed: "--danger",
};
const LIVE: ReadonlySet<LineState> = new Set(["waiting", "checking", "human"]);
const PILL = 250;

/** Miejsce etykiety: pierwszy od lewej odcinek między przecięciami, w którym się mieści, inaczej najszerszy. */
export function pillSpot(line: Pick<LinePlace, "x1" | "x2" | "crossings">, width = PILL): number {
  const stops = [line.x1, ...line.crossings, line.x2];
  let widest = { x: line.x1, size: 0 };
  for (let i = 1; i < stops.length; i += 1) {
    const from = stops[i - 1] as number;
    const size = (stops[i] as number) - from;
    if (size >= width + 28) return from + 14;
    if (size > widest.size) widest = { x: from, size };
  }
  return Math.max(line.x1, widest.x + (widest.size - width) / 2);
}

function LinesNodeImpl({ data }: NodeProps<LinesCanvasNode>) {
  const t = useT();
  const { lines, ghost, moving, editable, handlers, horizontal } = data;
  // geometria w układzie (wzdłuż, w poprzek); w poziomym osie zamieniają się miejscami
  const turn = (along: number, across: number) => (horizontal ? { x: along, y: across } : { x: across, y: along });
  const seg = (a1: number, c1: number, a2: number, c2: number) => {
    const [p, q] = [turn(a1, c1), turn(a2, c2)];
    return { x1: p.x, y1: p.y, x2: q.x, y2: q.y };
  };
  return (
    <div style={{ width: data.width, height: data.height }} className="relative">
      <svg aria-hidden width={data.width} height={data.height} className="pointer-events-none absolute inset-0 overflow-visible">
        {lines.map((l) => {
          const color = `rgb(var(${l.state ? COLORS[l.state] : "--lvl2"}))`;
          const live = l.state && LIVE.has(l.state);
          return (
            <g key={l.id} data-line={l.id} data-state={l.state} className="abpm-anim" opacity={moving === l.id ? 0.3 : 1}>
              <rect {...turn(l.y - 9, l.x1)} width={horizontal ? 18 : l.x2 - l.x1} height={horizontal ? l.x2 - l.x1 : 18} rx={9} fill={color} opacity={live ? 0.18 : 0.09} />
              <line {...seg(l.y, l.x1, l.y, l.x2)} stroke={color} strokeWidth={2.5} strokeDasharray="9 6" strokeLinecap="round" className={live ? "abpm-line-flow" : undefined} />
              {[l.x1, l.x2].map((x) => (
                <line key={x} {...seg(l.y - 10, x, l.y + 10, x)} stroke={color} strokeWidth={3} strokeLinecap="round" />
              ))}
              {l.crossings.map((x) => (
                <circle key={x} cx={turn(l.y, x).x} cy={turn(l.y, x).y} r={5.5} fill="rgb(var(--surface))" stroke={color} strokeWidth={2.5} />
              ))}
            </g>
          );
        })}
        {ghost && <line {...seg(ghost.y, ghost.x1, ghost.y, ghost.x2)} stroke="rgb(var(--lvl2))" strokeWidth={4} strokeDasharray="4 6" strokeLinecap="round" data-testid="checkpoint-ghost" />}
      </svg>
      {lines.map((l) => {
        const name = l.title || t("checkpoint.name");
        const state = l.state ? t(`checkpoint.state.${l.state}`) : "";
        const color = l.state ? COLORS[l.state] : "--lvl2";
        const Icon = l.state === "passed" || l.state === "corrected" ? Check : l.state === "rejected" || l.state === "failed" || l.state === "human" ? ShieldAlert : ShieldCheck;
        const keys = (e: KeyboardEvent) => {
          if (!editable) return;
          const [back, forth] = horizontal ? ["ArrowLeft", "ArrowRight"] : ["ArrowUp", "ArrowDown"];
          if (e.key === back || e.key === forth) {
            e.preventDefault();
            handlers.nudge?.(l.id, e.key === back ? -1 : 1);
          } else if (e.key === "Delete" || e.key === "Backspace") {
            e.preventDefault();
            handlers.remove?.(l.id);
          }
        };
        return (
          <div
            key={l.id}
            className={cn("abpm-anim nopan group absolute flex -translate-y-1/2 items-center rounded-full border-2 bg-surface shadow-sm hover:shadow-glow focus-within:shadow-glow", horizontal && "-translate-x-1/2", moving === l.id && "opacity-40")}
            style={{ ...(horizontal ? { left: l.y, top: pillSpot(l, 34) + 17, maxWidth: 180 } : { left: pillSpot(l), top: l.y, maxWidth: PILL + 40 }), borderColor: `rgb(var(${color}))`, pointerEvents: "auto" }}
          >
            <button
              type="button"
              data-checkpoint={l.id}
              aria-label={t("checkpoint.line", { name })}
              title={name}
              onClick={(e) => {
                // przeciąganie i klik wskaźnikiem obsługuje `press`; tu klawiatura i widoki bez edycji
                if (!editable || e.detail === 0) handlers.open?.(l.id);
              }}
              onPointerDown={editable ? (e) => handlers.press?.(l.id, e) : undefined}
              onKeyDown={keys}
              style={{ touchAction: "none", color: `rgb(var(${color}))` }}
              className={cn("flex min-w-0 items-center gap-1.5 rounded-full py-1 pr-2.5 text-xs font-semibold", editable ? "cursor-grab pl-1 active:cursor-grabbing" : "pl-2.5", !editable && !handlers.open && "cursor-default")}
            >
              {editable && <GripVertical size={14} aria-hidden className="shrink-0 opacity-60" />}
              <Icon size={15} aria-hidden className="shrink-0" />
              <span className="min-w-0 truncate text-text">{name}</span>
              {state && <span className="shrink-0 font-normal">{state}</span>}
            </button>
            {editable && (
              <button
                type="button"
                aria-label={t("checkpoint.remove", { name })}
                title={t("checkpoint.remove", { name })}
                onClick={() => handlers.remove?.(l.id)}
                className="mr-1 grid h-6 w-6 shrink-0 place-items-center rounded-full text-muted hover:bg-danger/10 hover:text-danger"
              >
                <Trash2 size={13} aria-hidden />
              </button>
            )}
          </div>
        );
      })}
    </div>
  );
}

export const LinesNode = memo(LinesNodeImpl);
