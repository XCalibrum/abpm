// SPDX-License-Identifier: LicenseRef-ABPM
import { photoImage, readPhoto } from "@/shared/look";
/** Rysunek Zatoki w stylu `penguins`: lodowe morze, ryby (zadania), śnieżki i pingwiny w oddali. */

/** Woda, góry lodowe na horyzoncie, dryfujący lód i śnieg. */
export function drawIceSea(ctx: CanvasRenderingContext2D, w: number, h: number, time: number, compact: boolean): void {
  const bay = readPhoto() ? photoImage("bay") : null;
  if (bay) {
    // kadr wypełnia scenę, przycięty z boków albo z dołu, horyzont zostaje u góry
    const k = Math.max(w / bay.naturalWidth, h / bay.naturalHeight);
    ctx.drawImage(bay, (w - bay.naturalWidth * k) / 2, 0, bay.naturalWidth * k, bay.naturalHeight * k);
    return;
  }
  const line = compact ? h * 0.2 : h * 0.24;
  const sky = ctx.createLinearGradient(0, 0, 0, line);
  sky.addColorStop(0, "#0a1b36");
  sky.addColorStop(1, "#2a5a86");
  ctx.fillStyle = sky;
  ctx.fillRect(0, 0, w, line);
  const water = ctx.createLinearGradient(0, line, 0, h);
  water.addColorStop(0, "#1d6f9a");
  water.addColorStop(1, "#06223b");
  ctx.fillStyle = water;
  ctx.fillRect(0, line, w, h - line);
  // zorza
  for (const [color, base, amp] of [["rgba(74,222,155,0.22)", 0.3, 0.16], ["rgba(122,162,255,0.18)", 0.55, 0.12]] as const) {
    ctx.strokeStyle = color;
    ctx.lineWidth = line * 0.22;
    ctx.beginPath();
    for (let x = 0; x <= w; x += 24) {
      const y = line * (base + Math.sin(x / (w * 0.16) + time * 0.25 + base * 9) * amp);
      if (x === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
    ctx.stroke();
  }
  // góry lodowe
  const peaks = [[0.02, 0.6], [0.11, 0.35], [0.2, 0.5], [0.62, 0.3], [0.74, 0.55], [0.86, 0.4], [0.97, 0.62]] as const;
  for (const [at, height] of peaks) {
    const x = at * w;
    const half = w * 0.06;
    ctx.fillStyle = "#cfe4f7";
    ctx.beginPath();
    ctx.moveTo(x - half, line);
    ctx.lineTo(x, line - line * height);
    ctx.lineTo(x + half, line);
    ctx.closePath();
    ctx.fill();
    ctx.fillStyle = "#8fb4d6";
    ctx.beginPath();
    ctx.moveTo(x, line - line * height);
    ctx.lineTo(x + half * 0.2, line);
    ctx.lineTo(x + half, line);
    ctx.closePath();
    ctx.fill();
  }
  // drobny lód i fale
  ctx.fillStyle = "rgba(225,242,255,0.35)";
  for (let i = 0; i < 26; i += 1) {
    const depth = ((i * 37) % 97) / 97;
    const x = (((i * 131) % 100) / 100) * w + Math.sin(time * 0.3 + i) * 10;
    const y = line + 8 + depth * (h - line - 16);
    ctx.beginPath();
    ctx.ellipse(x, y, 4 + depth * 14, 1.2 + depth * 2, 0, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.fillStyle = "rgba(255,255,255,0.75)";
  for (let i = 0; i < 40; i += 1) {
    const x = (((i * 61) % 100) / 100) * w + Math.sin(time * 0.6 + i) * 6;
    const y = (((i * 29) % 100) / 100 * h + time * (10 + (i % 5) * 3)) % h;
    ctx.beginPath();
    ctx.arc(x, y, 0.8 + (i % 3) * 0.5, 0, Math.PI * 2);
    ctx.fill();
  }
}

/** Ryba w punkcie (0, 0), płynąca w stronę `dir`, długości `L`; `alert` to otwarty pyszczek w trakcie ataku. */
export function drawFish(ctx: CanvasRenderingContext2D, L: number, dir: 1 | -1, color: string, time: number, moving: boolean, alert: boolean): void {
  const fish = readPhoto() ? photoImage("fish") : null;
  if (fish) {
    ctx.save();
    ctx.scale(dir, 1);
    ctx.translate(0, -L * 0.16);
    // kolor przebiegu (po nim rozróżnia się zadania) jako kreska pod rybą, czerwona przy alarmie
    ctx.fillStyle = alert ? "#ef4444" : color;
    ctx.fillRect(-L * 0.2, L * 0.23, L * 0.4, Math.max(2, L * 0.05));
    ctx.rotate(Math.sin(time * (moving ? 11 : 4)) * 0.06);
    ctx.drawImage(fish, -L * 0.5, -L * 0.18, L, (L * fish.naturalHeight) / fish.naturalWidth);
    ctx.restore();
    return;
  }
  const wag = Math.sin(time * (moving ? 11 : 4)) * L * 0.07;
  ctx.save();
  ctx.scale(dir, 1);
  ctx.translate(0, -L * 0.16);
  ctx.fillStyle = color;
  ctx.strokeStyle = "rgba(255,255,255,0.7)";
  ctx.lineWidth = Math.max(1, L * 0.025);
  ctx.beginPath();
  ctx.moveTo(-L * 0.28, 0);
  ctx.lineTo(-L * 0.52, -L * 0.2 + wag);
  ctx.lineTo(-L * 0.46, wag);
  ctx.lineTo(-L * 0.52, L * 0.2 + wag);
  ctx.closePath();
  ctx.fill();
  ctx.stroke();
  ctx.beginPath();
  ctx.ellipse(0, 0, L * 0.34, L * 0.19, 0, 0, Math.PI * 2);
  ctx.fill();
  ctx.stroke();
  ctx.beginPath();
  ctx.moveTo(-L * 0.08, -L * 0.17);
  ctx.quadraticCurveTo(L * 0.02, -L * 0.34, L * 0.13, -L * 0.17);
  ctx.closePath();
  ctx.fill();
  ctx.fillStyle = "#fff";
  ctx.beginPath();
  ctx.arc(L * 0.18, -L * 0.04, L * 0.065, 0, Math.PI * 2);
  ctx.fill();
  ctx.fillStyle = "#10131c";
  ctx.beginPath();
  ctx.arc(L * 0.2, -L * 0.04, L * 0.033, 0, Math.PI * 2);
  ctx.fill();
  if (alert) {
    ctx.beginPath();
    ctx.ellipse(L * 0.31, L * 0.05, L * 0.035, L * 0.05, 0, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.restore();
}

/** Śnieżka. */
export function drawSnowball(ctx: CanvasRenderingContext2D, x: number, y: number, r: number): void {
  ctx.fillStyle = "#ffffff";
  ctx.strokeStyle = "rgba(90,140,190,0.8)";
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.arc(x, y, r * 1.15, 0, Math.PI * 2);
  ctx.fill();
  ctx.stroke();
}

/** Daleki pingwin na małej krze z ławicą ryb wokół. */
export function drawFarPenguin(ctx: CanvasRenderingContext2D, x: number, y: number, r: number, color: string, fishes: number, time: number): void {
  ctx.fillStyle = "#dceefb";
  ctx.beginPath();
  ctx.ellipse(x, y + r * 1.2, r * 1.9, r * 0.45, 0, 0, Math.PI * 2);
  ctx.fill();
  ctx.fillStyle = "#16203a";
  ctx.beginPath();
  ctx.ellipse(x, y, r * 0.85, r * 1.25, 0, 0, Math.PI * 2);
  ctx.fill();
  ctx.fillStyle = "#fff";
  ctx.beginPath();
  ctx.ellipse(x, y + r * 0.25, r * 0.55, r * 0.9, 0, 0, Math.PI * 2);
  ctx.fill();
  ctx.fillStyle = color;
  ctx.fillRect(x - r * 0.75, y - r * 0.3, r * 1.5, r * 0.32);
  ctx.fillStyle = "#f59f1b";
  ctx.beginPath();
  ctx.moveTo(x - r * 0.22, y - r * 0.62);
  ctx.lineTo(x + r * 0.22, y - r * 0.62);
  ctx.lineTo(x, y - r * 0.38);
  ctx.closePath();
  ctx.fill();
  for (let i = 0; i < Math.min(7, fishes); i += 1) {
    const a = (i / Math.max(1, Math.min(7, fishes))) * Math.PI * 2 + 0.6;
    ctx.save();
    ctx.translate(x + Math.cos(a) * r * 2.8 + Math.sin(time * 0.6 + i), y + r * 1.4 + Math.abs(Math.sin(a)) * r * 1.3);
    drawFish(ctx, r * 1.1, Math.cos(a) > 0 ? -1 : 1, "#f7a63b", time + i, true, false);
    ctx.restore();
  }
}
