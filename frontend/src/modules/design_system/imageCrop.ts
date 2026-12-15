// SPDX-License-Identifier: LicenseRef-ABPM
/** Kadr zdjęcia jako ułamki oryginału (0 do 1): lewy górny róg oraz szerokość i wysokość. Oryginał się nie zmienia. */
export interface ImageCrop {
  x: number;
  y: number;
  w: number;
  h: number;
}

export const FULL_CROP: ImageCrop = { x: 0, y: 0, w: 1, h: 1 };
/** Najmniejszy kadr to 3% oryginału w każdą stronę, żeby ramka nie zniknęła. */
export const MIN_SIDE = 0.03;

/** Uchwyt ramki: strony świata (zmiana rozmiaru) albo przesunięcie całej ramki. */
export type DragMode = "move" | "n" | "s" | "e" | "w" | "ne" | "nw" | "se" | "sw";

const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v));
const round = (v: number) => Math.round(v * 10_000) / 10_000;

export const isFull = (c: ImageCrop | null | undefined): boolean => !c || (c.x <= 0.0001 && c.y <= 0.0001 && c.w >= 0.9999 && c.h >= 0.9999);

/** Kadr po przeciągnięciu o `dx`, `dy` (ułamki oryginału) od stanu początkowego `start`. Zawsze mieści się w zdjęciu. */
export function dragCrop(start: ImageCrop, mode: DragMode, dx: number, dy: number): ImageCrop {
  if (mode === "move") {
    return { ...start, x: round(clamp(start.x + dx, 0, 1 - start.w)), y: round(clamp(start.y + dy, 0, 1 - start.h)) };
  }
  let { x, y } = start;
  let right = start.x + start.w;
  let bottom = start.y + start.h;
  if (mode.includes("w")) x = clamp(start.x + dx, 0, right - MIN_SIDE);
  if (mode.includes("e")) right = clamp(right + dx, x + MIN_SIDE, 1);
  if (mode.includes("n")) y = clamp(start.y + dy, 0, bottom - MIN_SIDE);
  if (mode.includes("s")) bottom = clamp(bottom + dy, y + MIN_SIDE, 1);
  return { x: round(x), y: round(y), w: round(right - x), h: round(bottom - y) };
}

/** Krok klawiatury: strzałki przesuwają ramkę o 1% (Shift: o 5%), z Alt zmieniają jej rozmiar. */
export function nudgeCrop(c: ImageCrop, key: string, opts: { alt?: boolean; shift?: boolean } = {}): ImageCrop | null {
  const step = opts.shift ? 0.05 : 0.01;
  const dir: Record<string, [number, number]> = { ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step] };
  const d = dir[key];
  if (!d) return null;
  return dragCrop(c, opts.alt ? "se" : "move", d[0], d[1]);
}

/** Wymiary widocznego fragmentu w pikselach oryginału. */
export const cropPixels = (c: ImageCrop | null | undefined, w: number, h: number): { w: number; h: number } => {
  const k = c ?? FULL_CROP;
  return { w: Math.round(k.w * w), h: Math.round(k.h * h) };
};
