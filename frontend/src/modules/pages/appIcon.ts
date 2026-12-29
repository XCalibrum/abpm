// SPDX-License-Identifier: LicenseRef-ABPM
/** Ikona aplikacji strony: PNG 512×512 (base64) z wybranego obrazka (przycięty do kwadratu) albo z pierwszej litery
 *  nazwy. Przeglądarka przygotowuje go sama, serwer tylko sprawdza rozmiar. */

const SIZE = 512;

function canvas(): [HTMLCanvasElement, CanvasRenderingContext2D] | null {
  const el = document.createElement("canvas");
  el.width = el.height = SIZE;
  const ctx = el.getContext("2d");
  return ctx ? [el, ctx] : null;
}

const png = (el: HTMLCanvasElement) => el.toDataURL("image/png").split(",")[1] ?? "";

export function letterIcon(name: string): string {
  const made = canvas();
  if (!made) return "";
  const [el, ctx] = made;
  const hue = [...name].reduce((sum, ch) => (sum * 31 + (ch.codePointAt(0) ?? 0)) % 360, 7);
  ctx.fillStyle = `hsl(${hue} 55% 38%)`;
  ctx.fillRect(0, 0, SIZE, SIZE);
  ctx.fillStyle = "#fff";
  ctx.font = "600 280px system-ui, sans-serif";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText((name.trim()[0] ?? "X").toLocaleUpperCase(), SIZE / 2, SIZE / 2 + 20);
  return png(el);
}

export async function pictureIcon(file: File): Promise<string> {
  const image = await createImageBitmap(file);
  const made = canvas();
  if (!made) return "";
  const [el, ctx] = made;
  const side = Math.min(image.width, image.height);
  ctx.fillStyle = "#fff";
  ctx.fillRect(0, 0, SIZE, SIZE);
  ctx.drawImage(image, (image.width - side) / 2, (image.height - side) / 2, side, side, 0, 0, SIZE, SIZE);
  image.close();
  return png(el);
}
