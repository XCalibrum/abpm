// SPDX-License-Identifier: LicenseRef-ABPM
import { Maximize, Minimize, RotateCw } from "lucide-react";
import { useEffect, useId, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import { cn } from "@/shared/cn";
import { t } from "@/shared/i18n";
import { Button } from "./Button";
import type { IconBackground, IconCrop } from "./elementIcons";
import { clampCrop, clampZoom, cssTransform, drawCrop, fitZoom, MAX_ZOOM, MIN_ZOOM } from "./iconCrop";
import { Segmented } from "./Segmented";

export interface CropImage {
  /** obraz do rysowania podglądu w rozmiarach docelowych */
  img: CanvasImageSource;
  url: string;
  width: number;
  height: number;
}

const FRAME_RATIO = 0.72;
const PREVIEW_SIZES = [72, 40, 20] as const;
/** szachownica pod przezroczystym tłem */
const CHECKER = "repeating-conic-gradient(rgb(var(--raised)) 0% 25%, rgb(var(--surface)) 0% 50%) 50% / 16px 16px";

/** Podgląd ikony w rozmiarze z kafelka (72), awatara (40) i listy (20), rysowany tą samą geometrią co wynik. */
function Preview({ image, crop, size }: { image: CropImage; crop: IconCrop; size: number }) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = ref.current;
    const ctx = canvas?.getContext?.("2d");
    if (!canvas || !ctx) return;
    const px = size * (window.devicePixelRatio || 1);
    canvas.width = px;
    canvas.height = px;
    drawCrop(ctx, image.img, image.width, image.height, crop, px);
  }, [image, crop, size]);
  return <canvas ref={ref} aria-hidden className={cn("shrink-0 bg-accent/10", size >= 40 ? "rounded-xl" : "rounded-md")} style={{ width: size, height: size }} />;
}

/**
 * Edytor kadru obrazu w kwadratowej ramce: przeciąganie przesuwa, kółko i suwak powiększają,
 * przyciski obracają, dopasowują cały obraz albo wypełniają ramkę. Klawiatura: strzałki, + i −, R.
 * Komponent sterowany (`crop` + `onChange`), wynik rysuje `renderIcon` tą samą geometrią.
 */
export function ImageCropper({ image, crop, onChange, className }: { image: CropImage; crop: IconCrop; onChange: (next: IconCrop) => void; className?: string }) {
  const helpId = useId();
  const stageRef = useRef<HTMLDivElement>(null);
  const [stage, setStage] = useState(320);
  const drag = useRef<{ px: number; py: number; x: number; y: number } | null>(null);
  const frame = stage * FRAME_RATIO;
  const latest = useRef(crop);
  latest.current = crop;
  const set = (next: IconCrop) => onChange(clampCrop(image.width, image.height, next));
  const setRef = useRef(set);
  setRef.current = set;

  useEffect(() => {
    const el = stageRef.current;
    if (!el) return;
    const measure = () => setStage(el.clientWidth || 320);
    measure();
    if (typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  // kółko myszy: powiększenie (zdarzenie nie może być pasywne, żeby nie przewijać strony)
  useEffect(() => {
    const el = stageRef.current;
    if (!el) return;
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      const c = latest.current;
      setRef.current({ ...c, zoom: clampZoom(c.zoom * Math.exp(-e.deltaY * 0.0015)) });
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
  }, []);

  const onPointerDown = (e: PointerEvent) => {
    if (e.button !== 0) return;
    e.currentTarget.setPointerCapture?.(e.pointerId);
    drag.current = { px: e.clientX, py: e.clientY, x: crop.x, y: crop.y };
  };
  const onPointerMove = (e: PointerEvent) => {
    const d = drag.current;
    if (!d) return;
    set({ ...crop, x: d.x + (e.clientX - d.px) / frame, y: d.y + (e.clientY - d.py) / frame });
  };
  const onPointerUp = () => {
    drag.current = null;
  };
  const onKeyDown = (e: KeyboardEvent) => {
    const step = e.shiftKey ? 0.05 : 0.01;
    const moves: Record<string, [number, number]> = { ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step] };
    const move = moves[e.key];
    if (move) set({ ...crop, x: crop.x + move[0], y: crop.y + move[1] });
    else if (e.key === "+" || e.key === "=") set({ ...crop, zoom: crop.zoom * 1.1 });
    else if (e.key === "-" || e.key === "_") set({ ...crop, zoom: crop.zoom / 1.1 });
    else if (e.key === "r" || e.key === "R") rotate();
    else return;
    e.preventDefault();
  };
  const rotate = () => set({ ...crop, rotate: ((crop.rotate + 90) % 360) as IconCrop["rotate"] });
  // suwak w skali logarytmicznej: tyle samo ruchu na każde podwojenie
  const logMin = Math.log(MIN_ZOOM);
  const logMax = Math.log(MAX_ZOOM);
  const sliderValue = Math.round(((Math.log(crop.zoom) - logMin) / (logMax - logMin)) * 1000);

  return (
    <div className={cn("flex flex-col gap-4", className)}>
      {/* eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex, jsx-a11y/no-noninteractive-element-interactions -- ramka obsługiwana klawiaturą (strzałki, + i −, R) */}
      <div ref={stageRef} role="application" tabIndex={0} onPointerDown={onPointerDown} onPointerMove={onPointerMove} onPointerUp={onPointerUp} onPointerCancel={onPointerUp} onKeyDown={onKeyDown}
        aria-roledescription={t("icon.crop_area")}
        aria-label={t("icon.crop_area")}
        aria-describedby={helpId}
        data-testid="crop-stage"
        className="relative aspect-square w-full max-w-[22rem] cursor-grab touch-none select-none overflow-hidden rounded-xl border border-border outline-none focus-visible:ring-2 focus-visible:ring-accent active:cursor-grabbing"
        style={{ background: CHECKER }}
      >
        <img
          src={image.url}
          alt=""
          draggable={false}
          className="pointer-events-none absolute left-1/2 top-1/2 max-w-none"
          style={{ width: image.width, height: image.height, transformOrigin: "0 0", transform: cssTransform(image.width, image.height, crop, frame) }}
        />
        <div
          aria-hidden
          className="pointer-events-none absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 rounded-xl ring-2 ring-white/90"
          style={{ width: frame, height: frame, boxShadow: "0 0 0 9999px rgb(0 0 0 / 0.55)" }}
        />
      </div>
      <p id={helpId} className="sr-only">
        {t("icon.crop_help")}
      </p>
      <label className="flex max-w-[22rem] items-center gap-3 text-sm">
        <span className="shrink-0 text-muted">{t("icon.zoom")}</span>
        <input
          type="range"
          min={0}
          max={1000}
          value={sliderValue}
          onChange={(e) => set({ ...crop, zoom: Math.exp(logMin + (Number(e.target.value) / 1000) * (logMax - logMin)) })}
          className="w-full accent-[rgb(var(--accent))]"
        />
      </label>
      <div className="flex flex-wrap items-center gap-2">
        <Button onClick={rotate} aria-label={t("icon.rotate")} title={t("icon.rotate")}>
          <RotateCw size={16} aria-hidden />
        </Button>
        <Button onClick={() => set({ ...crop, x: 0, y: 0, zoom: fitZoom(image.width, image.height, crop.rotate) })}>
          <Minimize size={16} aria-hidden />
          {t("icon.fit")}
        </Button>
        <Button onClick={() => set({ ...crop, x: 0, y: 0, zoom: 1 })}>
          <Maximize size={16} aria-hidden />
          {t("icon.fill")}
        </Button>
        <Segmented<IconBackground>
          label={t("icon.background")}
          value={crop.background}
          onChange={(background) => set({ ...crop, background })}
          options={[
            { value: "none", label: t("icon.bg_none") },
            { value: "light", label: t("icon.bg_light") },
            { value: "dark", label: t("icon.bg_dark") },
          ]}
        />
      </div>
      <div className="flex items-end gap-4" aria-label={t("icon.preview")} role="img">
        {PREVIEW_SIZES.map((size) => (
          <Preview key={size} image={image} crop={crop} size={size} />
        ))}
      </div>
    </div>
  );
}
