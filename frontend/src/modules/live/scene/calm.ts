// SPDX-License-Identifier: LicenseRef-ABPM
/** Rysunek Zatoki w stylu `sea`: płaskie nocne morze, łódki (zadania) i ośmiornice w oddali, w przygaszonych kolorach. */

/** Niebo z księżycem, wysepki na horyzoncie, spokojna woda i bąbelki. */
export function drawCalmSea(ctx: CanvasRenderingContext2D, w: number, h: number, time: number, compact: boolean): void {
  const line = compact ? h * 0.2 : h * 0.24;
  const sky = ctx.createLinearGradient(0, 0, 0, line);
  sky.addColorStop(0, "#141f36");
  sky.addColorStop(1, "#3d5575");
  ctx.fillStyle = sky;
  ctx.fillRect(0, 0, w, line);
  ctx.fillStyle = "#dfe6ee";
  ctx.beginPath();
  ctx.arc(w * 0.44, line * 0.4, line * 0.17, 0, Math.PI * 2);
  ctx.fill();
  const water = ctx.createLinearGradient(0, line, 0, h);
  water.addColorStop(0, "#2f5a70");
  water.addColorStop(1, "#0c1e33");
  ctx.fillStyle = water;
  ctx.fillRect(0, line, w, h - line);
  // wysepki: jaśniejsza i ciemniejsza połowa, jak góry lodowe u pingwinów
  const isles = [[0.05, 0.42], [0.13, 0.24], [0.66, 0.2], [0.93, 0.36]] as const;
  for (const [at, height] of isles) {
    const x = at * w;
    const half = w * 0.065;
    const top = line - line * height;
    ctx.fillStyle = "#5b6f86";
    ctx.beginPath();
    ctx.moveTo(x - half, line);
    ctx.quadraticCurveTo(x - half * 0.4, top, x, top);
    ctx.quadraticCurveTo(x + half * 0.4, top, x + half, line);
    ctx.fill();
    ctx.fillStyle = "#47596f";
    ctx.beginPath();
    ctx.moveTo(x, top);
    ctx.quadraticCurveTo(x + half * 0.4, top, x + half, line);
    ctx.lineTo(x + half * 0.15, line);
    ctx.fill();
  }
  // odblask księżyca i krótkie fale
  ctx.strokeStyle = "rgba(205,225,238,0.2)";
  ctx.lineWidth = 1.5;
  ctx.lineCap = "round";
  for (let i = 0; i < 34; i += 1) {
    const depth = ((i * 37) % 97) / 97;
    const moon = i < 7;
    const x = (moon ? 0.44 + (((i * 13) % 7) - 3) * 0.006 : ((i * 131) % 100) / 100) * w + Math.sin(time * 0.5 + i) * 8;
    const y = line + 8 + (moon ? (i / 7) * 0.4 : depth) * (h - line - 16);
    const half = 5 + depth * 14;
    ctx.beginPath();
    ctx.moveTo(x - half, y);
    ctx.quadraticCurveTo(x, y - 2 - depth * 3, x + half, y);
    ctx.stroke();
  }
  ctx.fillStyle = "rgba(220,235,245,0.3)";
  for (let i = 0; i < 24; i += 1) {
    const span = h - line;
    const x = (((i * 61) % 100) / 100) * w + Math.sin(time * 0.6 + i) * 6;
    const y = h - (((((i * 29) % 100) / 100) * span + time * (6 + (i % 5) * 2)) % span);
    ctx.beginPath();
    ctx.arc(x, y, 0.8 + (i % 3) * 0.6, 0, Math.PI * 2);
    ctx.fill();
  }
}

/** Łódka w punkcie (0, 0) na wodzie, płynąca w stronę `dir`, długości `L`; `alert` to lampka w trakcie ataku. */
export function drawBoat(ctx: CanvasRenderingContext2D, L: number, dir: 1 | -1, color: string, time: number, moving: boolean, alert: boolean): void {
  ctx.save();
  ctx.scale(dir, 1);
  ctx.strokeStyle = "rgba(223,232,242,0.65)";
  ctx.lineWidth = Math.max(1, L * 0.022);
  ctx.lineJoin = "round";
  ctx.lineCap = "round";
  if (moving) {
    ctx.beginPath();
    ctx.moveTo(-L * 0.5, 0);
    ctx.lineTo(-L * 0.72 - Math.sin(time * 6) * L * 0.04, 0);
    ctx.stroke();
  }
  // maszt, grot i fok w kolorze agenta
  ctx.beginPath();
  ctx.moveTo(0, -L * 0.14);
  ctx.lineTo(0, -L * 0.68);
  ctx.stroke();
  ctx.fillStyle = color;
  ctx.beginPath();
  ctx.moveTo(-L * 0.03, -L * 0.66);
  ctx.quadraticCurveTo(-L * 0.3, -L * 0.42, -L * 0.34, -L * 0.2);
  ctx.lineTo(-L * 0.03, -L * 0.2);
  ctx.closePath();
  ctx.fill();
  ctx.stroke();
  ctx.fillStyle = "#cbd6e2";
  ctx.beginPath();
  ctx.moveTo(L * 0.04, -L * 0.56);
  ctx.lineTo(L * 0.28, -L * 0.2);
  ctx.lineTo(L * 0.04, -L * 0.2);
  ctx.closePath();
  ctx.fill();
  // kadłub
  ctx.fillStyle = "#6f6259";
  ctx.beginPath();
  ctx.moveTo(-L * 0.46, -L * 0.14);
  ctx.lineTo(L * 0.5, -L * 0.14);
  ctx.quadraticCurveTo(L * 0.4, L * 0.05, L * 0.22, L * 0.05);
  ctx.lineTo(-L * 0.28, L * 0.05);
  ctx.quadraticCurveTo(-L * 0.42, L * 0.03, -L * 0.46, -L * 0.14);
  ctx.closePath();
  ctx.fill();
  ctx.stroke();
  if (alert) {
    ctx.fillStyle = "#f2cf7a";
    ctx.beginPath();
    ctx.arc(L * 0.4, -L * 0.22, L * 0.055, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.restore();
}

/** Kula ośmiornicy: ciemna z jasną obwódką, żeby była widoczna na nocnej wodzie. */
export function drawInk(ctx: CanvasRenderingContext2D, x: number, y: number, r: number): void {
  ctx.fillStyle = "#101726";
  ctx.strokeStyle = "rgba(205,222,240,0.75)";
  ctx.lineWidth = 1.2;
  ctx.beginPath();
  ctx.arc(x, y, r, 0, Math.PI * 2);
  ctx.fill();
  ctx.stroke();
}

/** Daleka ośmiornica z małymi łódkami wokół. */
export function drawFarOctopus(ctx: CanvasRenderingContext2D, x: number, y: number, r: number, color: string, boats: number, time: number): void {
  ctx.strokeStyle = color;
  ctx.lineWidth = r * 0.28;
  ctx.lineCap = "round";
  for (let i = -2; i <= 2; i += 1) {
    ctx.beginPath();
    ctx.moveTo(x + i * r * 0.3, y + r * 0.5);
    ctx.quadraticCurveTo(x + i * r * 0.55, y + r * 1.5, x + i * r * 0.75 + Math.sin(time * 1.5 + i) * r * 0.2, y + r * 1.3);
    ctx.stroke();
  }
  ctx.fillStyle = color;
  ctx.beginPath();
  ctx.ellipse(x, y, r, r * 1.05, 0, 0, Math.PI * 2);
  ctx.fill();
  for (const side of [-1, 1]) {
    ctx.fillStyle = "#fff";
    ctx.beginPath();
    ctx.arc(x + side * r * 0.36, y, r * 0.24, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "#10131c";
    ctx.beginPath();
    ctx.arc(x + side * r * 0.36, y + r * 0.04, r * 0.12, 0, Math.PI * 2);
    ctx.fill();
  }
  const shown = Math.min(7, boats);
  for (let i = 0; i < shown; i += 1) {
    const a = (i / shown) * Math.PI * 2 + 0.6;
    ctx.save();
    ctx.translate(x + Math.cos(a) * r * 2.8 + Math.sin(time * 0.6 + i), y + r * 1.2 + Math.abs(Math.sin(a)) * r * 1.3);
    drawBoat(ctx, r * 1.2, Math.cos(a) > 0 ? -1 : 1, color, time + i, false, false);
    ctx.restore();
  }
}
