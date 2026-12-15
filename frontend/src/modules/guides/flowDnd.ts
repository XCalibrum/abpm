// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Przeciąganie wskaźnikiem na schemacie przewodnika (ta sama zasada co na kanwie procesu): źródło wywołuje `arm`
 * w `pointerdown`, dopiero ruch o ≥ 4 px zaczyna przeciąganie (klik bez ruchu nadal otwiera krok), celem jest
 * najbliższy punkt „+” (`data-slot`) w promieniu przyciągania. Escape anuluje.
 */
import { useSyncExternalStore, type PointerEvent as ReactPointerEvent } from "react";
import type { StepKind } from "./model";

export type FlowPayload = { from: "palette"; kind: StepKind; label: string } | { from: "step"; uid: string; kind: StepKind; label: string };

export interface FlowDrag {
  payload: FlowPayload;
  /** indeks punktu „+” pod wskaźnikiem (0 = przed pierwszym krokiem) */
  target: number | null;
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

/** Najbliższy punkt „+” w promieniu przyciągania. */
export function nearestSlot(x: number, y: number, root: ParentNode = document): number | null {
  let best: number | null = null;
  let bestD = SNAP;
  root.querySelectorAll<HTMLElement>("[data-slot]").forEach((el) => {
    const r = el.getBoundingClientRect();
    const d = Math.hypot(x - (r.left + r.width / 2), y - (r.top + r.height / 2));
    if (d <= bestD) {
      bestD = d;
      best = Number(el.dataset.slot);
    }
  });
  return best;
}

function move(e: PointerEvent) {
  if (armed && !drag) {
    if (Math.hypot(e.clientX - armed.x, e.clientY - armed.y) < THRESHOLD) return;
    drag = { payload: armed.payload, target: null, x: e.clientX, y: e.clientY };
  }
  if (!drag) return;
  drag = { ...drag, x: e.clientX, y: e.clientY, target: nearestSlot(e.clientX, e.clientY) };
  emit();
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
