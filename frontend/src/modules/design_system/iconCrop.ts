// SPDX-License-Identifier: LicenseRef-ABPM
import type { IconBackground, IconCrop } from "./elementIcons";

/**
 * Geometria kadru ikony. Ta sama dla podglądu (transformacja CSS) i dla obrazu wynikowego (canvas),
 * więc ikona wygląda dokładnie tak, jak w ramce edytora.
 *
 * Ramka ma bok `frame`. Środek obrazu leży w środku ramki przesuniętym o (`x`, `y`) × bok ramki.
 * Przy `zoom = 1` obraz (po obrocie) pokrywa ramkę krótszym bokiem.
 */

export const ICON_SIZE = 160; // ponad 2× kafelka (72 px), ostra ikona na ekranach o dużej gęstości
export const MIN_ZOOM = 0.2;
export const MAX_ZOOM = 10;
/** Najdłuższy bok oryginału zapisywanego do ponownego kadrowania. */
export const SOURCE_MAX_SIDE = 1600;
export const SOURCE_MAX_BYTES = 4 * 1024 * 1024;
export const ICON_MAX_BYTES = 256 * 1024;

export const BACKGROUNDS: Record<IconBackground, string | null> = { none: null, light: "#ffffff", dark: "#1e222e" };

export function rotatedSize(w: number, h: number, rotate: number): [number, number] {
  return rotate % 180 === 0 ? [w, h] : [h, w];
}

/** Skala obrazu w ramce o boku `frame` (piksele ramki na piksel obrazu). */
export function scaleFor(w: number, h: number, crop: IconCrop, frame: number): number {
  const [rw, rh] = rotatedSize(w, h, crop.rotate);
  return (frame / Math.min(rw, rh)) * crop.zoom;
}

/** Powiększenie, przy którym cały obraz mieści się w ramce (logo z marginesem zamiast przycięcia). */
export function fitZoom(w: number, h: number, rotate: number): number {
  const [rw, rh] = rotatedSize(w, h, rotate);
  return Math.max(MIN_ZOOM, Math.min(rw, rh) / Math.max(rw, rh));
}

export function clampZoom(zoom: number): number {
  return Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, zoom));
}

/** Przesunięcie ograniczone tak, żeby obraz zawsze dotykał środka ramki (nie da się go zgubić). */
export function clampCrop(w: number, h: number, crop: IconCrop): IconCrop {
  const zoom = clampZoom(crop.zoom);
  const [rw, rh] = rotatedSize(w, h, crop.rotate);
  const s = scaleFor(w, h, { ...crop, zoom }, 1);
  const maxX = (rw * s) / 2;
  const maxY = (rh * s) / 2;
  const clamp = (v: number, m: number) => Math.min(m, Math.max(-m, v));
  return { ...crop, zoom, x: clamp(crop.x, maxX), y: clamp(crop.y, maxY) };
}

/** Transformacja CSS obrazu (`transform-origin: 0 0`, obraz zaczepiony w środku ramki). */
export function cssTransform(w: number, h: number, crop: IconCrop, frame: number): string {
  const s = scaleFor(w, h, crop, frame);
  return `translate(${crop.x * frame}px, ${crop.y * frame}px) rotate(${crop.rotate}deg) scale(${s}) translate(-50%, -50%)`;
}

/** Rysuje kadr na płótnie o boku `size` (tło, przesunięcie, obrót, skala jak w podglądzie). */
export function drawCrop(ctx: CanvasRenderingContext2D, img: CanvasImageSource, w: number, h: number, crop: IconCrop, size: number) {
  ctx.clearRect(0, 0, size, size);
  const fill = BACKGROUNDS[crop.background];
  if (fill) {
    ctx.fillStyle = fill;
    ctx.fillRect(0, 0, size, size);
  }
  ctx.save();
  ctx.imageSmoothingEnabled = true;
  ctx.imageSmoothingQuality = "high";
  ctx.translate(size / 2 + crop.x * size, size / 2 + crop.y * size);
  ctx.rotate((crop.rotate * Math.PI) / 180);
  const s = scaleFor(w, h, crop, size);
  ctx.scale(s, s);
  ctx.drawImage(img, -w / 2, -h / 2, w, h);
  ctx.restore();
}

function toBlob(canvas: HTMLCanvasElement, type: string, quality: number): Promise<Blob | null> {
  return new Promise((resolve) => canvas.toBlob(resolve, type, quality));
}

/** WebP, a gdy przeglądarka go nie koduje, PNG. */
async function encode(canvas: HTMLCanvasElement, quality: number): Promise<Blob> {
  const webp = await toBlob(canvas, "image/webp", quality);
  if (webp && webp.type === "image/webp") return webp;
  const png = await toBlob(canvas, "image/png", 1);
  if (!png) throw new Error("icon.encode_failed");
  return png;
}

/**
 * Pomniejszanie wielokrokowe (najwyżej o połowę na krok): duże zdjęcie zmniejszone jednym ruchem
 * do 128 px traci szczegóły i ma schodki.
 */
function downscaled(img: CanvasImageSource, w: number, h: number, target: number): { src: CanvasImageSource; w: number; h: number } {
  let src = img;
  let cw = w;
  let ch = h;
  while (Math.min(cw, ch) / 2 >= target) {
    const c = document.createElement("canvas");
    c.width = Math.round(cw / 2);
    c.height = Math.round(ch / 2);
    const ctx = c.getContext("2d");
    if (!ctx) break;
    ctx.imageSmoothingQuality = "high";
    ctx.drawImage(src, 0, 0, c.width, c.height);
    src = c;
    cw = c.width;
    ch = c.height;
  }
  return { src, w: cw, h: ch };
}

/** Gotowa ikona: kwadrat `size`×`size` z kadru, zoptymalizowany do wyświetlenia na kafelkach. */
export async function renderIcon(img: CanvasImageSource, w: number, h: number, crop: IconCrop, size = ICON_SIZE): Promise<Blob> {
  // pomniejszenie do rozdzielczości potrzebnej przy tym powiększeniu (z zapasem 2×)
  const scale = scaleFor(w, h, crop, size);
  const target = Math.max(1, Math.round(Math.min(w, h) * scale * 2));
  const small = downscaled(img, w, h, target);
  const canvas = document.createElement("canvas");
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("icon.encode_failed");
  drawCrop(ctx, small.src, small.w, small.h, crop, size);
  for (const q of [0.92, 0.8, 0.6]) {
    const blob = await encode(canvas, q);
    if (blob.size <= ICON_MAX_BYTES) return blob;
  }
  throw new Error("icon.too_large");
}

export interface LoadedImage {
  img: CanvasImageSource;
  width: number;
  height: number;
  /** oryginał do zapisu (zmniejszony, gdy był za duży) */
  blob: Blob;
  /** adres do podglądu w `<img>` (zwolnić przez `URL.revokeObjectURL`) */
  url: string;
}

const ACCEPTED = new Set(["image/png", "image/jpeg", "image/webp", "image/gif"]);

async function decode(blob: Blob): Promise<{ img: CanvasImageSource; width: number; height: number }> {
  if (typeof createImageBitmap === "function") {
    const bmp = await createImageBitmap(blob);
    return { img: bmp, width: bmp.width, height: bmp.height };
  }
  const url = URL.createObjectURL(blob);
  try {
    const el = new Image();
    el.src = url;
    await el.decode();
    return { img: el, width: el.naturalWidth, height: el.naturalHeight };
  } finally {
    URL.revokeObjectURL(url);
  }
}

/**
 * Wczytuje obraz z dysku, schowka albo serwera. Zbyt duży oryginał (bok > 1600 px, plik > 4 MB,
 * typ spoza PNG/JPEG/WebP/GIF) jest zmniejszany, żeby zapis był lekki.
 */
export async function loadImage(blob: Blob): Promise<LoadedImage> {
  if (!blob.type.startsWith("image/") || blob.type === "image/svg+xml") throw new Error("icon.not_image");
  let decoded: { img: CanvasImageSource; width: number; height: number };
  try {
    decoded = await decode(blob);
  } catch {
    throw new Error("icon.not_image");
  }
  let out = blob;
  const longest = Math.max(decoded.width, decoded.height);
  if (longest > SOURCE_MAX_SIDE || blob.size > SOURCE_MAX_BYTES || !ACCEPTED.has(blob.type)) {
    const k = Math.min(1, SOURCE_MAX_SIDE / longest);
    const canvas = document.createElement("canvas");
    canvas.width = Math.max(1, Math.round(decoded.width * k));
    canvas.height = Math.max(1, Math.round(decoded.height * k));
    const ctx = canvas.getContext("2d");
    if (!ctx) throw new Error("icon.encode_failed");
    ctx.imageSmoothingQuality = "high";
    ctx.drawImage(decoded.img, 0, 0, canvas.width, canvas.height);
    out = await encode(canvas, 0.9);
    decoded = { img: canvas, width: canvas.width, height: canvas.height };
  }
  return { ...decoded, blob: out, url: URL.createObjectURL(out) };
}
