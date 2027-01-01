// SPDX-License-Identifier: LicenseRef-ABPM
/** Przeciąganie wskaźnikiem jak na schemacie procesu: ruch od 4 px, „duch” przy kursorze, Escape anuluje. */
import { useCallback, useEffect, useRef, useState, type PointerEvent as ReactPointerEvent } from "react";
import { createPortal } from "react-dom";

interface Drag<T> {
  payload: T;
  label: string;
  x: number;
  y: number;
}

export function usePointerDrag<T>(selector: string, onDrop: (payload: T, target: HTMLElement, at: { x: number; y: number }) => void) {
  const [drag, setDrag] = useState<Drag<T> | null>(null);
  const [over, setOver] = useState<string | null>(null);
  const drop = useRef(onDrop);
  drop.current = onDrop;
  const stop = useRef<(() => void) | null>(null);
  useEffect(() => () => stop.current?.(), []);

  const arm = useCallback(
    (e: ReactPointerEvent, payload: T, label: string) => {
      if (e.button !== 0) return;
      stop.current?.();
      const from = { x: e.clientX, y: e.clientY };
      let moving = false;
      const find = (x: number, y: number) => document.elementFromPoint?.(x, y)?.closest<HTMLElement>(selector) ?? null;
      const end = () => {
        window.removeEventListener("pointermove", move);
        window.removeEventListener("pointerup", up);
        window.removeEventListener("pointercancel", end);
        window.removeEventListener("keydown", key);
        stop.current = null;
        setDrag(null);
        setOver(null);
      };
      const move = (ev: PointerEvent) => {
        if (!moving && Math.hypot(ev.clientX - from.x, ev.clientY - from.y) < 4) return;
        moving = true;
        setDrag({ payload, label, x: ev.clientX, y: ev.clientY });
        const target = find(ev.clientX, ev.clientY);
        setOver(target ? (Object.values(target.dataset)[0] ?? null) : null);
      };
      const up = (ev: PointerEvent) => {
        const target = moving ? find(ev.clientX, ev.clientY) : null;
        if (moving) {
          // przeglądarka wysyła po przeciągnięciu jeszcze `click` na źródle
          const swallow = (c: Event) => c.stopPropagation();
          window.addEventListener("click", swallow, { capture: true, once: true });
          window.setTimeout(() => window.removeEventListener("click", swallow, true), 50);
        }
        end();
        if (target) drop.current(payload, target, { x: ev.clientX, y: ev.clientY });
      };
      const key = (ev: KeyboardEvent) => ev.key === "Escape" && end();
      window.addEventListener("pointermove", move);
      window.addEventListener("pointerup", up);
      window.addEventListener("pointercancel", end);
      window.addEventListener("keydown", key);
      stop.current = end;
    },
    [selector],
  );

  const ghost = drag
    ? createPortal(
        <div aria-hidden className="pointer-events-none fixed z-[100] rounded-md border border-accent bg-surface px-2.5 py-1.5 text-sm shadow-lg" style={{ left: drag.x + 12, top: drag.y + 8 }}>
          {drag.label}
        </div>,
        document.body,
      )
    : null;
  return { arm, over, ghost, dragging: drag !== null };
}
