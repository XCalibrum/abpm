// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Przeciąganie wskaźnikiem na schemacie przewodnika (ta sama zasada co na kanwie procesu): źródło wywołuje `arm`
 * w `pointerdown`, dopiero ruch o ≥ 4 px zaczyna przeciąganie (klik bez ruchu nadal otwiera krok). Upuszcza się
 * gdziekolwiek nad schematem (`data-flow`): miejsce wyznaczają środki bloczków (`data-step`), a schemat z pomiarów
 * pokazuje, jak się rozsuną. Escape anuluje.
 */
import { useSyncExternalStore, type PointerEvent as ReactPointerEvent } from "react";
import type { StepKind } from "./model";

export type FlowPayload = { from: "palette"; kind: StepKind; label: string } | { from: "step"; uid: string; kind: StepKind; label: string };

export interface FlowDrag {
  payload: FlowPayload;
  /** miejsce wstawienia (0 = przed pierwszym krokiem), `null` poza schematem */
  target: number | null;
  /** położenie bloczków sprzed rozsunięcia (razem z „+” pod spodem) i napisu „Koniec” */
  units: { top: number; height: number }[];
  end: number;
  x: number;
  y: number;
}

export const THRESHOLD = 4;
export const SNAP = 64;

let drag: FlowDrag | null = null;
let armed: { payload: FlowPayload; x: number; y: number; id: number } | null = null;
let onDrop: ((payload: FlowPayload, slot: number) => void) | null = null;
const listeners = new Set<() => void>();
const emit = () => listeners.forEach((l) => l());

/**
 * Miejsce pod wskaźnikiem. Liczy z `offsetTop`, którego nie zmienia animowane przesunięcie (`transform`), więc
 * rozsuwające się bloczki nie przestawiają celu z powrotem.
 */
export function measure(x: number, y: number, root: ParentNode = document): Pick<FlowDrag, "target" | "units" | "end"> {
  const flow = root.querySelector<HTMLElement>("[data-flow]");
  if (!flow) return { target: null, units: [], end: 0 };
  const units = Array.from(flow.querySelectorAll<HTMLElement>("[data-step]"), (el) => ({ top: el.offsetTop, height: el.offsetHeight }));
  const end = flow.querySelector<HTMLElement>("[data-flow-end]")?.offsetTop ?? 0;
  const r = flow.getBoundingClientRect();
  const over = x >= r.left - SNAP && x <= r.right + SNAP && y >= r.top - SNAP && y <= r.bottom + SNAP * 2;
  return { target: over ? units.filter((u) => r.top + u.top + u.height / 2 < y).length : null, units, end };
}

function move(e: PointerEvent) {
  if (armed && !drag) {
    if (Math.hypot(e.clientX - armed.x, e.clientY - armed.y) < THRESHOLD) return;
    drag = { payload: armed.payload, target: null, units: [], end: 0, x: e.clientX, y: e.clientY };
  }
  if (!drag) return;
  drag = { ...drag, x: e.clientX, y: e.clientY, ...measure(e.clientX, e.clientY) };
  emit();
}

/** Kliknięcie, które przeglądarka wysyła po upuszczeniu, nie ma otwierać kroku. */
function swallowClick() {
  const stop = (e: Event) => {
    e.stopPropagation();
    e.preventDefault();
  };
  window.addEventListener("click", stop, { capture: true, once: true });
  setTimeout(() => window.removeEventListener("click", stop, true), 0);
}

function finish(accept: boolean) {
  const current = drag;
  window.removeEventListener("pointermove", move);
  window.removeEventListener("pointerup", up);
  window.removeEventListener("pointercancel", cancel);
  window.removeEventListener("keydown", key);
  armed = null;
  drag = null;
  emit();
  if (current) swallowClick();
  if (accept && current && current.target !== null) onDrop?.(current.payload, current.target);
}
const up = () => finish(true);
const cancel = () => finish(false);
const key = (e: KeyboardEvent) => e.key === "Escape" && finish(false);

export const flowDnd = {
  /** Zdarzenie upuszczenia podaje schemat (jedna instancja naraz). */
  setHandler(fn: (payload: FlowPayload, slot: number) => void) {
    onDrop = fn;
  },
  arm(e: ReactPointerEvent, payload: FlowPayload) {
    if (e.button !== 0) return;
    armed = { payload, x: e.clientX, y: e.clientY, id: e.pointerId };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
    window.addEventListener("pointercancel", cancel);
    window.addEventListener("keydown", key);
  },
  subscribe(l: () => void) {
    listeners.add(l);
    return () => listeners.delete(l);
  },
  get: () => drag,
};

export const useFlowDrag = () => useSyncExternalStore(flowDnd.subscribe, flowDnd.get, () => null);
