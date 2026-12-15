// SPDX-License-Identifier: LicenseRef-ABPM
import { RotateCcw } from "lucide-react";
import { useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import { useT } from "@/shared/i18n";
import { Button } from "./Button";
import { ImageView, imageUrl } from "./ImageView";
import { InputField } from "./InputField";
import { cropPixels, dragCrop, FULL_CROP, isFull, nudgeCrop, type DragMode, type ImageCrop } from "./imageCrop";

const HANDLES: { mode: DragMode; pos: string; cursor: string }[] = [
  { mode: "nw", pos: "left-0 top-0 -translate-x-1/2 -translate-y-1/2", cursor: "nwse-resize" },
  { mode: "n", pos: "left-1/2 top-0 -translate-x-1/2 -translate-y-1/2", cursor: "ns-resize" },
  { mode: "ne", pos: "left-full top-0 -translate-x-1/2 -translate-y-1/2", cursor: "nesw-resize" },
  { mode: "e", pos: "left-full top-1/2 -translate-x-1/2 -translate-y-1/2", cursor: "ew-resize" },
  { mode: "se", pos: "left-full top-full -translate-x-1/2 -translate-y-1/2", cursor: "nwse-resize" },
  { mode: "s", pos: "left-1/2 top-full -translate-x-1/2 -translate-y-1/2", cursor: "ns-resize" },
  { mode: "sw", pos: "left-0 top-full -translate-x-1/2 -translate-y-1/2", cursor: "nesw-resize" },
  { mode: "w", pos: "left-0 top-1/2 -translate-x-1/2 -translate-y-1/2", cursor: "ew-resize" },
];

const MAX_WIDTH = 4000;

export interface ImageSetup {
  crop: ImageCrop | null;
  /** szerokość wyświetlenia w px, 0 = pełna szerokość miejsca */
  width: number;
}

/**
 * Edytor zdjęcia: przeciągnij ramkę (albo jej uchwyty), żeby wybrać wyświetlany fragment, ustaw szerokość.
 * Podgląd pod spodem pokazuje wynik na żywo. Strzałki przesuwają ramkę, z Alt zmieniają jej rozmiar (Shift = większy krok).
 */
export function ImageEditor({ imageId, value, onChange, alt = "" }: { imageId: string; value: ImageSetup; onChange: (next: ImageSetup) => void; alt?: string }) {
  const t = useT();
  const stage = useRef<HTMLDivElement>(null);
  const drag = useRef<{ mode: DragMode; px: number; py: number; start: ImageCrop } | null>(null);
  const [natural, setNatural] = useState<{ w: number; h: number } | null>(null);
  const crop = value.crop ?? FULL_CROP;
  // zawężanie kadru przepisuje szerokość do widocznego fragmentu (w pikselach oryginału)
  const widthOf = (c: ImageCrop | null) => (natural ? Math.min(MAX_WIDTH, cropPixels(c, natural.w, natural.h).w) : value.width);
  const set = (next: ImageCrop) => {
    const crop = isFull(next) ? null : next;
    onChange({ ...value, crop, width: crop ? widthOf(crop) : value.width });
  };

  const down = (mode: DragMode) => (e: PointerEvent<HTMLElement>) => {
    e.preventDefault();
    e.stopPropagation();
    e.currentTarget.setPointerCapture?.(e.pointerId);
    drag.current = { mode, px: e.clientX, py: e.clientY, start: crop };
  };
  const move = (e: PointerEvent<HTMLElement>) => {
    const d = drag.current;
    const box = stage.current?.getBoundingClientRect();
    if (!d || !box || box.width === 0 || box.height === 0) return;
    set(dragCrop(d.start, d.mode, (e.clientX - d.px) / box.width, (e.clientY - d.py) / box.height));
  };
  const up = () => void (drag.current = null);
  const key = (e: KeyboardEvent<HTMLElement>) => {
    const next = nudgeCrop(crop, e.key, { alt: e.altKey, shift: e.shiftKey });
    if (!next) return;
    e.preventDefault();
    set(next);
  };

  const px = natural ? cropPixels(value.crop, natural.w, natural.h) : null;
  const ratio = px && px.w > 0 ? px.h / px.w : 0;
  const shownWidth = value.width || px?.w || 0;
  const setWidth = (w: number) => onChange({ ...value, width: Math.max(0, Math.min(MAX_WIDTH, Math.round(w) || 0)) });
  return (
    <div className="space-y-3">
      <p className="text-xs text-muted">{t("image.edit_hint")}</p>
      <div className="flex justify-center rounded-lg border border-border bg-raised p-3">
        <div ref={stage} className="relative inline-block max-w-full select-none overflow-hidden touch-none" data-testid="image-stage">
          <img src={imageUrl(imageId)} alt="" draggable={false} onLoad={(e) => setNatural({ w: e.currentTarget.naturalWidth, h: e.currentTarget.naturalHeight })} className="block max-h-[360px] max-w-full" />
          {/* ramka kadru to własny widżet (przeciąganie i strzałki), nie zwykły element statyczny */}
          {/* eslint-disable jsx-a11y/no-noninteractive-element-interactions, jsx-a11y/no-noninteractive-tabindex */}
          <div
            role="application"
            tabIndex={0}
            aria-label={t("image.frame")}
            data-testid="crop-frame"
            onPointerDown={down("move")}
            onPointerMove={move}
            onPointerUp={up}
            onPointerCancel={up}
            onKeyDown={key}
            style={{ left: `${crop.x * 100}%`, top: `${crop.y * 100}%`, width: `${crop.w * 100}%`, height: `${crop.h * 100}%`, boxShadow: "0 0 0 9999px rgba(0,0,0,0.55)" }}
            className="absolute cursor-move border-2 border-accent outline-none focus-visible:ring-2 focus-visible:ring-accent/60"
          >
            {HANDLES.map((h) => (
              <span key={h.mode} data-handle={h.mode} onPointerDown={down(h.mode)} onPointerMove={move} onPointerUp={up} onPointerCancel={up} style={{ cursor: h.cursor }} className={`absolute h-3 w-3 rounded-sm border border-bg bg-accent ${h.pos}`} />
            ))}
          </div>
          {/* eslint-enable jsx-a11y/no-noninteractive-element-interactions, jsx-a11y/no-noninteractive-tabindex */}
        </div>
      </div>
      <div className="flex flex-wrap items-end gap-3">
        <InputField label={t("image.width")} type="number" min={0} max={MAX_WIDTH} value={String(value.width)} onChange={(v) => setWidth(Number(v))} className="w-32" />
        <InputField label={t("image.height")} type="number" min={0} value={ratio && shownWidth ? String(Math.round(shownWidth * ratio)) : ""} onChange={(v) => ratio && setWidth(Number(v) / ratio)} className="w-32" />
        <Button variant="ghost" disabled={!value.crop} onClick={() => onChange({ ...value, crop: null, width: natural ? Math.min(MAX_WIDTH, natural.w) : value.width })}>
          <RotateCcw size={14} aria-hidden /> {t("image.crop_reset")}
        </Button>
        {px && <p className="pb-2 text-xs text-muted">{t("image.crop_size", { w: px.w, h: px.h })}</p>}
      </div>
      <p className="text-xs text-muted">{t("image.width_hint")}</p>
      <div>
        <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-muted">{t("image.preview")}</p>
        <div className="rounded-lg border border-border p-3">
          <ImageView imageId={imageId} crop={value.crop} width={value.width} alt={alt} />
        </div>
      </div>
    </div>
  );
}
