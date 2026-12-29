// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Paski przewijania schematu w układzie poziomym: pokazują, ile procesu jest poza ekranem, i przesuwają widok
 * (uchwyt, klik w tor, strzałki). Wygląd idzie za stylem schematu (`canvasStyles.css`).
 */
import { useReactFlow, useStore } from "@xyflow/react";
import { useRef, type KeyboardEvent, type PointerEvent as ReactPointerEvent } from "react";
import { useT } from "@/shared/i18n";

export interface Scroll {
  /** długość treści z widokiem (px ekranu) */
  total: number;
  /** uchwyt: początek i długość jako część toru (0–1) */
  start: number;
  size: number;
}

/** Zakres przewijania jednej osi; `null`, gdy cała treść jest na ekranie. */
export function scrollRange(offset: number, content: number, view: number): Scroll | null {
  if (view <= 0 || (offset >= -1 && offset + content <= view + 1)) return null;
  const from = Math.min(0, offset);
  const total = Math.max(view, offset + content) - from;
  return { total, start: from ? -from / total : 0, size: view / total };
}

const STEP = 60;

function Bar({ axis, scroll, both, move, controls }: { controls: string; axis: "x" | "y"; scroll: Scroll; both: boolean; move: (axis: "x" | "y", by: number) => void }) {
  const t = useT();
  const track = useRef<HTMLDivElement>(null);
  const x = axis === "x";
  const length = () => (x ? track.current?.clientWidth : track.current?.clientHeight) || 1;
  /** chwycenie uchwytu: skala z chwili chwycenia, żeby zakres nie „pływał” w trakcie */
  const grab = (e: ReactPointerEvent) => {
    e.preventDefault();
    e.stopPropagation();
    const scale = scroll.total / length();
    let last = x ? e.clientX : e.clientY;
    const drag = (ev: PointerEvent) => {
      const now = x ? ev.clientX : ev.clientY;
      move(axis, (now - last) * scale);
      last = now;
    };
    const stop = () => {
      window.removeEventListener("pointermove", drag);
      window.removeEventListener("pointerup", stop);
      window.removeEventListener("pointercancel", stop);
    };
    window.addEventListener("pointermove", drag);
    window.addEventListener("pointerup", stop);
    window.addEventListener("pointercancel", stop);
  };
  /** klik w tor obok uchwytu: o prawie cały ekran */
  const page = (e: ReactPointerEvent) => {
    const box = track.current?.getBoundingClientRect();
    if (!box) return;
    const at = ((x ? e.clientX - box.left : e.clientY - box.top) / length());
    move(axis, (at < scroll.start ? -1 : 1) * scroll.size * scroll.total * 0.9);
  };
  const keys = (e: KeyboardEvent) => {
    const by = e.key === (x ? "ArrowLeft" : "ArrowUp") ? -STEP : e.key === (x ? "ArrowRight" : "ArrowDown") ? STEP : 0;
    if (!by) return;
    e.preventDefault();
    move(axis, by);
  };
  const percent = `${scroll.size * 100}%`;
  const at = `${scroll.start * 100}%`;
  return (
    <div ref={track} onPointerDown={page} data-scrollbar={axis} className={`abpm-scroll nopan nowheel absolute z-10 ${x ? `bottom-1 left-2 h-2.5 ${both ? "right-5" : "right-2"}` : `right-1 top-2 w-2.5 ${both ? "bottom-5" : "bottom-2"}`}`}>
      <div
        role="scrollbar"
        aria-controls={controls}
        tabIndex={0}
        aria-label={t(x ? "process.scroll.x" : "process.scroll.y")}
        aria-orientation={x ? "horizontal" : "vertical"}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={scroll.size >= 1 ? 0 : Math.round((scroll.start / (1 - scroll.size)) * 100)}
        onPointerDown={grab}
        onKeyDown={keys}
        className="abpm-scroll-thumb absolute"
        style={x ? { left: at, width: percent, top: 0, bottom: 0 } : { top: at, height: percent, left: 0, right: 0 }}
      />
    </div>
  );
}

export function CanvasScrollbars({ width, height, controls }: { width: number; height: number; /** id kanwy */ controls: string }) {
  const rf = useReactFlow();
  const [x, y, zoom] = useStore((s) => s.transform);
  const viewW = useStore((s) => s.width);
  const viewH = useStore((s) => s.height);
  const h = scrollRange(x, width * zoom, viewW);
  const v = scrollRange(y, height * zoom, viewH);
  const move = (axis: "x" | "y", by: number) => {
    const vp = rf.getViewport();
    void rf.setViewport(axis === "x" ? { ...vp, x: vp.x - by } : { ...vp, y: vp.y - by });
  };
  return (
    <>
      {h && <Bar axis="x" controls={controls} scroll={h} both={!!v} move={move} />}
      {v && <Bar axis="y" controls={controls} scroll={v} both={!!h} move={move} />}
    </>
  );
}
