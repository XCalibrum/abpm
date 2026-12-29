// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Dodawanie, przesuwanie i usuwanie linii punktów kontrolnych na kanwie. Linia staje tylko w granicach między rzędami
 * kroków (`linePositions`): przeciągana przeskakuje na najbliższą z nich, strzałki na etykiecie idą o jedną.
 */
import { useReactFlow } from "@xyflow/react";
import { useEffect, useRef, useState, type PointerEvent as ReactPointerEvent, type RefObject } from "react";
import { useT } from "@/shared/i18n";
import { cut, linePositions, nearest, type LinePosition } from "./checkpoints";
import type { Layout } from "./layout";
import { edgePanDelta } from "./pointerDnd";
import { newCheckpoint, type ProcessSpec } from "./processApi";

interface Options {
  spec: ProcessSpec;
  /** definicja w widoku (zwinięte grupy i pętle) i jej układ */
  view: ProcessSpec;
  layout: Layout;
  toReal: (after: string[]) => string[];
  box: RefObject<HTMLDivElement | null>;
  onChange: (spec: ProcessSpec) => void;
  onOpen?: (id: string) => void;
  onNotice: (text: string) => void;
  onRemoved: (before: ProcessSpec, message: string) => void;
}

const key = (spec: ProcessSpec, after: string[]) => cut(spec, { after }).map((e) => e.id).sort().join();

export function useLineEditing(options: Options) {
  const t = useT();
  const rf = useReactFlow();
  const latest = useRef(options);
  latest.current = options;
  const [drag, setDrag] = useState<{ id: string | null; y: number | null } | null>(null);
  const cancel = useRef<() => void>(() => undefined);
  // kliknięcie, które kończy przeciąganie z palety, nie dodaje drugiej linii
  const dragged = useRef(false);
  useEffect(() => () => cancel.current(), []);

  const nameOf = (id: string) => latest.current.spec.checkpoints?.find((c) => c.id === id)?.title || t("checkpoint.name");
  const positions = (id: string | null) => {
    const { view, layout } = latest.current;
    // `linePositions` liczy wzdłuż procesu jako `y`, w układzie poziomym to `x` kroków
    const rects = layout.horizontal ? new Map([...layout.steps].map(([step, p]) => [step, { rect: { y: p.rect.x, h: p.rect.w } }])) : layout.steps;
    return linePositions(view, rects, id);
  };

  const place = (id: string | null, at: LinePosition) => {
    const { spec, onChange, onNotice, toReal } = latest.current;
    const after = toReal(at.after);
    if (id === null) {
      const point = newCheckpoint(spec, t("checkpoint.name"), after);
      onChange({ ...spec, checkpoints: [...(spec.checkpoints ?? []), point] });
      onNotice(t("checkpoint.added"));
    } else {
      onChange({ ...spec, checkpoints: (spec.checkpoints ?? []).map((c) => (c.id === id ? { ...c, after } : c)) });
      onNotice(t("checkpoint.moved", { name: nameOf(id) }));
    }
  };

  /** Klik w paletę: linia w ostatnim wolnym miejscu (przed końcem procesu). */
  const add = () => {
    if (dragged.current) {
      dragged.current = false;
      return;
    }
    const last = positions(null).at(-1);
    if (last) place(null, last);
    else latest.current.onNotice(t("checkpoint.no_place"));
  };

  const remove = (id: string) => {
    const { spec, onChange, onNotice, onRemoved } = latest.current;
    const name = nameOf(id);
    onChange({ ...spec, checkpoints: (spec.checkpoints ?? []).filter((c) => c.id !== id) });
    onRemoved(spec, t("checkpoint.removed", { name }));
    onNotice(t("checkpoint.removed", { name }));
  };

  const nudge = (id: string, step: -1 | 1) => {
    const { view } = latest.current;
    const line = view.checkpoints?.find((c) => c.id === id);
    if (!line) return;
    const list = positions(id);
    const here = key(view, line.after);
    const at = list.findIndex((p) => key(view, p.after) === here);
    const next = at < 0 ? undefined : list[at + step];
    if (next) place(id, next);
  };

  /** Chwycenie etykiety linii (`id`) albo przycisku w palecie (`null`); krótki klik w etykietę otwiera ustawienia. */
  const press = (id: string | null, event: ReactPointerEvent) => {
    if (event.button !== 0) return;
    cancel.current();
    dragged.current = false;
    const from = { x: event.clientX, y: event.clientY };
    let last = from;
    let active = false;
    let chosen: LinePosition | null = null;
    let frame = 0;
    const update = () => {
      const rect = latest.current.box.current?.getBoundingClientRect();
      const inside = !!rect && last.x >= rect.left && last.x <= rect.right && last.y >= rect.top && last.y <= rect.bottom;
      const list = inside ? positions(id) : [];
      chosen = list.length ? (list[nearest(list, rf.screenToFlowPosition(last)[latest.current.layout.horizontal ? "x" : "y"])] ?? null) : null;
      setDrag({ id, y: chosen?.y ?? null });
    };
    const pan = () => {
      const rect = latest.current.box.current?.getBoundingClientRect();
      if (rect) {
        const { dx, dy } = edgePanDelta(rect, last.x, last.y);
        if (dx || dy) {
          const vp = rf.getViewport();
          void rf.setViewport({ x: vp.x + dx, y: vp.y + dy, zoom: vp.zoom });
          update();
        }
      }
      frame = window.requestAnimationFrame(pan);
    };
    const move = (e: PointerEvent) => {
      last = { x: e.clientX, y: e.clientY };
      if (!active) {
        if (Math.hypot(last.x - from.x, last.y - from.y) < 4) return;
        active = true;
        dragged.current = true;
        frame = window.requestAnimationFrame(pan);
      }
      e.preventDefault();
      update();
    };
    const finish = () => {
      window.cancelAnimationFrame(frame);
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      window.removeEventListener("pointercancel", abort);
      window.removeEventListener("keydown", keys);
      setDrag(null);
    };
    const up = () => {
      finish();
      if (!active) {
        if (id !== null) latest.current.onOpen?.(id);
      } else if (chosen) place(id, chosen);
    };
    const abort = () => {
      finish();
      chosen = null;
    };
    const keys = (e: KeyboardEvent) => e.key === "Escape" && abort();
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
    window.addEventListener("pointercancel", abort);
    window.addEventListener("keydown", keys);
    cancel.current = finish;
  };

  return { drag, add, remove, nudge, press };
}
