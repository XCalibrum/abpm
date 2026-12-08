// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Przeciąganie wskaźnikiem — adaptacja xbpm `editor/canvas/pointerDnd.ts` (M69): jedna maszyna dla palety
 * i kroków na kanwie. Zdarzenia wskaźnika zamiast HTML5 DnD: własny „duch”, podświetlanie celów, przyciąganie
 * do najbliższego „+”, auto-przesuwanie widoku i ten sam efekt w każdej przeglądarce. Źródło wywołuje `arm`
 * w `pointerdown`; dopiero ruch o ≥ 4 px zaczyna przeciąganie (klik bez ruchu nadal otwiera krok).
 * Cele = punkty „+” (`data-point`); decyzję i upuszczenie podaje kanwa (`DragSession`). Escape / utrata okna anuluje.
 * Zmiany względem xbpm: tylko cele-punkty (bez kart z pod-blokami), ładunki: rodzaj z palety albo krok.
 */
import { useSyncExternalStore } from "react";
import type { StepKind } from "./processApi";

export type DragPayload = { kind: "palette"; step: StepKind; label: string } | { kind: "step"; id: string; step: StepKind; label: string };

export interface DropVerdict {
  ok: boolean;
  /** opis dla ducha i czytnika ekranu („Wstawię między…” / powód odmowy) */
  text: string;
}

export interface DragSession {
  /** wszystkie dozwolone punkty dla ładunku (podświetlane podczas przeciągania) */
  valid(payload: DragPayload): ReadonlySet<string>;
  check(payload: DragPayload, point: string): DropVerdict;
  drop(payload: DragPayload, point: string): void;
  /** komunikat po upuszczeniu poza celem albo anulowaniu */
  missed?(payload: DragPayload): void;
}

export interface DragState {
  phase: "idle" | "active";
  payload: DragPayload | null;
  target: string | null;
  verdict: DropVerdict | null;
  points: ReadonlySet<string>;
}

const EMPTY: ReadonlySet<string> = new Set();
const IDLE: DragState = { phase: "idle", payload: null, target: null, verdict: null, points: EMPTY };

export const DRAG_THRESHOLD = 4;
/** promień (px ekranu), w którym najbliższy „+” jest celem bez trafiania dokładnie w przycisk */
export const SNAP_RADIUS = 56;

let state: DragState = IDLE;
let pos = { x: 0, y: 0 };
let session: DragSession | null = null;
let armed: { payload: DragPayload; x: number; y: number; pointerId: number } | null = null;
const listeners = new Set<() => void>();
const posListeners = new Set<() => void>();
const emit = () => listeners.forEach((l) => l());
const emitPos = () => posListeners.forEach((l) => l());

function setState(next: DragState) {
  state = next;
  emit();
}

// ---------------------------------------------------------------- rozpoznawanie celu

function elementsAt(x: number, y: number): Element[] {
  if (typeof document.elementsFromPoint === "function") return document.elementsFromPoint(x, y);
  const one = typeof document.elementFromPoint === "function" ? document.elementFromPoint(x, y) : null;
  return one ? [one] : [];
}

/** Cel pod kursorem: „+” trafiony wprost, inaczej najbliższy dozwolony „+” w promieniu przyciągania. */
export function resolveTarget(x: number, y: number, allowed: ReadonlySet<string>): string | null {
  for (const el of elementsAt(x, y)) {
    const hit = el.closest<HTMLElement>("[data-point]");
    if (hit) return hit.dataset.point ?? null;
  }
  let best: { key: string; d: number } | null = null;
  for (const el of document.querySelectorAll<HTMLElement>("[data-point]")) {
    const key = el.dataset.point ?? "";
    if (!allowed.has(key)) continue;
    const r = el.getBoundingClientRect();
    if (!r.width && !r.height) continue;
    const d = Math.hypot(x - (r.left + r.width / 2), y - (r.top + r.height / 2));
    if (d <= SNAP_RADIUS && (!best || d < best.d)) best = { key, d };
  }
  return best?.key ?? null;
}

// ---------------------------------------------------------------- cykl przeciągania

let stopClick: ((e: Event) => void) | null = null;

/** Po przeciągnięciu przeglądarka i tak wysyła `click` na źródle — połykamy go, by nie otwierać kroku. */
function suppressClick() {
  if (stopClick) window.removeEventListener("click", stopClick, true);
  const handler = (e: Event) => {
    e.stopPropagation();
    e.preventDefault();
    window.removeEventListener("click", handler, true);
    if (stopClick === handler) stopClick = null;
  };
  stopClick = handler;
  window.addEventListener("click", handler, true);
  window.setTimeout(() => {
    window.removeEventListener("click", handler, true);
    if (stopClick === handler) stopClick = null;
  }, 80);
}

function detach() {
  window.removeEventListener("pointermove", onMove);
  window.removeEventListener("pointerup", onUp);
  window.removeEventListener("pointercancel", onCancel);
  window.removeEventListener("keydown", onKey, true);
  window.removeEventListener("blur", onCancel as () => void);
  document.documentElement.classList.remove("abpm-dragging");
}

function finish() {
  framePending = false;
  detach();
  armed = null;
  setState(IDLE);
}

function reevaluate() {
  const payload = state.payload;
  if (state.phase !== "active" || !payload || !session) return;
  let target: string | null = null;
  let verdict: DropVerdict | null = null;
  try {
    target = resolveTarget(pos.x, pos.y, state.points);
    verdict = target ? session.check(payload, target) : null;
  } catch {
    target = null; // błąd decyzji = brak celu, nigdy wyjątek w obsłudze zdarzenia
    verdict = null;
  }
  if (target === state.target) return;
  setState({ ...state, target, verdict });
}

/** Harmonogram rozpoznawania celu (klatka animacji); testy podstawiają wersję synchroniczną. */
export const dragScheduler: { request: (cb: () => void) => void } = {
  request: (cb) => void window.requestAnimationFrame(() => cb()),
};
let framePending = false;

function scheduleEvaluate() {
  if (framePending) return;
  framePending = true;
  dragScheduler.request(() => {
    framePending = false;
    reevaluate();
  });
}

const foreign = (e: PointerEvent) => !!armed && e.pointerId !== undefined && e.pointerId !== armed.pointerId;

function onMove(e: PointerEvent) {
  if (!armed || foreign(e)) return;
  if (e.buttons === 0) return onCancel(); // zgubiony `pointerup` (puszczenie poza oknem)
  pos = { x: e.clientX, y: e.clientY };
  if (state.phase === "idle") {
    if (Math.hypot(e.clientX - armed.x, e.clientY - armed.y) < DRAG_THRESHOLD || !session) return;
    document.documentElement.classList.add("abpm-dragging");
    setState({ phase: "active", payload: armed.payload, target: null, verdict: null, points: session.valid(armed.payload) });
  }
  emitPos();
  scheduleEvaluate();
}

function onUp(e: PointerEvent) {
  if (!armed || foreign(e)) return;
  if (state.phase !== "active") return finish();
  const { payload } = state;
  const s = session;
  let target: string | null = null;
  let verdict: DropVerdict | null = null;
  try {
    pos = { x: e.clientX, y: e.clientY };
    reevaluate();
    ({ target, verdict } = state);
    suppressClick();
  } finally {
    finish();
  }
  if (!payload || !s) return;
  if (target && verdict?.ok) s.drop(payload, target);
  else s.missed?.(payload);
}

function onCancel(e?: Event) {
  if (e && armed && foreign(e as PointerEvent)) return;
  const payload = state.payload;
  const wasActive = state.phase === "active";
  finish();
  if (wasActive && payload) session?.missed?.(payload);
}

function onKey(e: KeyboardEvent) {
  if (e.key !== "Escape") return;
  e.preventDefault();
  e.stopPropagation();
  if (state.phase === "active") suppressClick();
  onCancel();
}

export const dragStore = {
  setSession(next: DragSession): () => void {
    session = next;
    return () => {
      if (session !== next) return;
      if (state.phase === "active" || armed) finish();
      session = null;
    };
  },
  /** `pointerdown` źródła: tylko lewy przycisk / dotyk / pióro; jedno przeciąganie naraz. */
  arm(e: { button: number; clientX: number; clientY: number; pointerId?: number }, payload: DragPayload) {
    if (e.button !== 0 || armed || !session) return;
    armed = { payload, x: e.clientX, y: e.clientY, pointerId: e.pointerId ?? 1 };
    pos = { x: e.clientX, y: e.clientY };
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
    window.addEventListener("pointercancel", onCancel);
    window.addEventListener("keydown", onKey, true);
    window.addEventListener("blur", onCancel as () => void);
  },
  /** ponowne rozpoznanie celu pod nieruchomym kursorem (po przesunięciu widoku) */
  refresh: reevaluate,
  getState: () => state,
  getPos: () => pos,
  subscribe(l: () => void) {
    listeners.add(l);
    return () => void listeners.delete(l);
  },
  subscribePos(l: () => void) {
    posListeners.add(l);
    return () => void posListeners.delete(l);
  },
};

export function useDragState(): DragState {
  return useSyncExternalStore(dragStore.subscribe, dragStore.getState, dragStore.getState);
}

export function useDragPos(): { x: number; y: number } {
  return useSyncExternalStore(dragStore.subscribePos, dragStore.getPos, dragStore.getPos);
}

/** Przesunięcie widoku (px na klatkę) dla kursora blisko krawędzi kanwy; narasta ku krawędzi. Poza kanwą — zero. */
export function edgePanDelta(rect: { left: number; right: number; top: number; bottom: number }, x: number, y: number, zone = 56, max = 16): { dx: number; dy: number } {
  if (x < rect.left || x > rect.right || y < rect.top || y > rect.bottom) return { dx: 0, dy: 0 };
  const ramp = (inside: number) => Math.max(2, Math.round((Math.min(zone, inside) / zone) * max));
  let dx = 0;
  let dy = 0;
  if (x < rect.left + zone) dx = ramp(rect.left + zone - x);
  else if (x > rect.right - zone) dx = -ramp(x - (rect.right - zone));
  if (y < rect.top + zone) dy = ramp(rect.top + zone - y);
  else if (y > rect.bottom - zone) dy = -ramp(y - (rect.bottom - zone));
  return { dx, dy };
}

/** Testy: czyści stan globalny. */
export function resetDrag() {
  if (state.phase === "active" || armed) finish();
  session = null;
  armed = null;
}
