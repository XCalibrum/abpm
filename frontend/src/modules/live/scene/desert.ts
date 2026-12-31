// SPDX-License-Identifier: LicenseRef-ABPM
/** Rysunek Zatoki w stylu `egypt`: pustynia z piramidami i Nilem, skarabeusze (zadania), kule piasku i wielbłądy w oddali. */

const PYRAMIDS = [[0.1, 0.78, 0.085], [0.2, 0.52, 0.06], [0.27, 0.3, 0.035], [0.72, 0.42, 0.05], [0.83, 0.68, 0.075]] as const;
const BIRDS = [[0, 0.22], [0.035, 0.34], [0.07, 0.19]] as const;

function triangle(ctx: CanvasRenderingContext2D, ax: number, ay: number, bx: number, by: number, cx: number, cy: number, color: string): void {
  ctx.fillStyle = color;
  ctx.beginPath();
  ctx.moveTo(ax, ay);
  ctx.lineTo(bx, by);
  ctx.lineTo(cx, cy);
  ctx.closePath();
  ctx.fill();
}

/** Krokodyl płynący w lewo: grzbiet, ogon i oko nad wodą; `u` to skala (długość około 60 `u`). */
function drawCrocodile(ctx: CanvasRenderingContext2D, x: number, y: number, u: number, time: number): void {
  ctx.fillStyle = "#6f9a4a";
  ctx.beginPath();
  ctx.moveTo(x - 30 * u, y);
  ctx.quadraticCurveTo(x - 22 * u, y - 5 * u, x - 14 * u, y - 4 * u);
  ctx.quadraticCurveTo(x - 11 * u, y - 10 * u, x - 6 * u, y - 5 * u);
  for (let i = 0; i < 5; i += 1) {
    ctx.lineTo(x + (i * 5 - 2) * u, y - 9 * u);
    ctx.lineTo(x + (i * 5 + 1) * u, y - 5 * u);
  }
  ctx.quadraticCurveTo(x + 30 * u, y - 6 * u, x + 36 * u, y - (8 + Math.sin(time * 2) * 2) * u);
  ctx.lineTo(x + 28 * u, y);
  ctx.closePath();
  ctx.fill();
  ctx.fillStyle = "#f4e36a";
  ctx.beginPath();
  ctx.arc(x - 10 * u, y - 6 * u, 1.8 * u, 0, Math.PI * 2);
  ctx.fill();
}

/** Nocne niebo z księżycem, piramidy i Sfinks na horyzoncie, piasek z wydmami, Nil, ptaki i niesione ziarna. */
export function drawDesert(ctx: CanvasRenderingContext2D, w: number, h: number, time: number, compact: boolean): void {
  const line = compact ? h * 0.2 : h * 0.24;
  const sky = ctx.createLinearGradient(0, 0, 0, line);
  sky.addColorStop(0, "#1b1b45");
  sky.addColorStop(1, "#b9684a");
  ctx.fillStyle = sky;
  ctx.fillRect(0, 0, w, line);
  const sand = ctx.createLinearGradient(0, line, 0, h);
  sand.addColorStop(0, "#8d6433");
  sand.addColorStop(1, "#3d2a18");
  ctx.fillStyle = sand;
  ctx.fillRect(0, line, w, h - line);
  ctx.fillStyle = "rgba(255,255,255,0.7)";
  for (let i = 0; i < 30; i += 1) {
    ctx.beginPath();
    ctx.arc((((i * 61) % 100) / 100) * w, (((i * 29) % 100) / 100) * line * 0.6, 0.6 + (i % 3) * 0.4, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.fillStyle = "#f3e7c0";
  ctx.beginPath();
  ctx.arc(w * 0.58, line * 0.34, line * 0.13, 0, Math.PI * 2);
  ctx.fill();
  for (const [at, height, width] of PYRAMIDS) {
    const x = at * w;
    const half = w * width;
    const top = line - line * height;
    triangle(ctx, x - half, line, x, top, x + half, line, "#d2a05c");
    triangle(ctx, x, top, x + half, line, x + half * 0.25, line, "#96693a");
  }
  // Sfinks: łapy, grzbiet i głowa w nemes
  const sx = w * 0.42;
  const u = line * 0.011;
  ctx.fillStyle = "#c08f4e";
  ctx.beginPath();
  ctx.moveTo(sx - 34 * u, line);
  ctx.lineTo(sx - 34 * u, line - 6 * u);
  ctx.lineTo(sx - 12 * u, line - 8 * u);
  ctx.lineTo(sx - 6 * u, line - 18 * u);
  ctx.lineTo(sx - 13 * u, line - 20 * u);
  ctx.quadraticCurveTo(sx - 9 * u, line - 44 * u, sx, line - 44 * u);
  ctx.quadraticCurveTo(sx + 9 * u, line - 44 * u, sx + 13 * u, line - 20 * u);
  ctx.lineTo(sx + 7 * u, line - 18 * u);
  ctx.quadraticCurveTo(sx + 34 * u, line - 22 * u, sx + 40 * u, line);
  ctx.closePath();
  ctx.fill();
  // klucz ptaków przelatujący po niebie
  ctx.strokeStyle = "rgba(255,250,235,0.85)";
  ctx.lineWidth = 1.4;
  for (const [dx, dy] of BIRDS) {
    const x = ((time * 0.012 + dx) % 1.2) * w - w * 0.1;
    const y = line * dy + Math.sin(time * 1.3 + dx * 90) * 2;
    const flap = 3 + Math.sin(time * 5 + dx * 120) * 2;
    ctx.beginPath();
    ctx.moveTo(x - 6, y - flap);
    ctx.quadraticCurveTo(x - 2, y - 2, x, y);
    ctx.quadraticCurveTo(x + 2, y - 2, x + 6, y - flap);
    ctx.stroke();
  }
  // Nil pod horyzontem
  ctx.fillStyle = "#28566a";
  ctx.beginPath();
  ctx.moveTo(0, line + h * 0.008);
  for (let x = 0; x <= w; x += 32) ctx.lineTo(x, line + h * 0.008 + Math.sin(x / (w * 0.13)) * h * 0.005);
  for (let x = w; x >= 0; x -= 32) ctx.lineTo(x, line + h * 0.04 + Math.sin(x / (w * 0.17) + 2) * h * 0.007);
  ctx.closePath();
  ctx.fill();
  drawCrocodile(ctx, ((time * 0.008 + 0.62) % 1.2) * w - w * 0.1, line + h * 0.026, h * 0.0022, time);
  // wydmy i ziarna niesione wiatrem
  ctx.strokeStyle = "rgba(240,205,140,0.22)";
  ctx.lineWidth = 2;
  for (let i = 0; i < 22; i += 1) {
    const depth = ((i * 37) % 97) / 97;
    const x = (((i * 131) % 100) / 100) * w;
    const y = line + h * 0.07 + depth * (h - line - h * 0.09);
    ctx.beginPath();
    ctx.moveTo(x - 10 - depth * 40, y);
    ctx.quadraticCurveTo(x, y - 3 - depth * 8, x + 10 + depth * 40, y);
    ctx.stroke();
  }
  ctx.fillStyle = "rgba(250,220,160,0.55)";
  for (let i = 0; i < 36; i += 1) {
    const x = ((((i * 61) % 100) / 100) * w + time * (18 + (i % 5) * 7)) % w;
    const y = line + (((i * 29) % 100) / 100) * (h - line) + Math.sin(time * 1.5 + i) * 3;
    ctx.fillRect(x, y, 3 + (i % 3) * 2, 1);
  }
}

/** Skarabeusz w punkcie (0, 0), idący w stronę `dir`, długości `L`; `alert` to otwarte szczęki w trakcie ataku. */
export function drawScarab(ctx: CanvasRenderingContext2D, L: number, dir: 1 | -1, color: string, time: number, moving: boolean, alert: boolean): void {
  const step = Math.sin(time * (moving ? 13 : 4)) * L * 0.045;
  ctx.save();
  ctx.scale(dir, 1);
  ctx.translate(0, -L * 0.18);
  ctx.strokeStyle = "#1d150f";
  ctx.lineWidth = Math.max(1, L * 0.045);
  ctx.lineCap = "round";
  for (const [i, at] of [-0.18, 0, 0.18].entries()) {
    const s = i % 2 ? -step : step;
    for (const side of [1, -1]) {
      ctx.beginPath();
      ctx.moveTo(at * L, side * L * 0.1);
      ctx.lineTo(at * L + at * L * 0.3 + s, side * L * 0.22);
      ctx.lineTo(at * L + at * L * 0.8 + s, side * L * 0.28);
      ctx.stroke();
    }
  }
  // głowa i szczęki
  ctx.fillStyle = "#2b2118";
  ctx.beginPath();
  ctx.ellipse(L * 0.28, 0, L * 0.11, L * 0.12, 0, 0, Math.PI * 2);
  ctx.fill();
  const open = alert ? 0.11 : 0.05;
  ctx.beginPath();
  ctx.moveTo(L * 0.36, -L * 0.05);
  ctx.lineTo(L * 0.47, -L * open);
  ctx.moveTo(L * 0.36, L * 0.05);
  ctx.lineTo(L * 0.47, L * open);
  ctx.stroke();
  // pokrywy w kolorze agenta, złota obwódka i szew
  ctx.fillStyle = color;
  ctx.strokeStyle = "#f0cd72";
  ctx.lineWidth = Math.max(1, L * 0.03);
  ctx.beginPath();
  ctx.ellipse(-L * 0.04, 0, L * 0.28, L * 0.2, 0, 0, Math.PI * 2);
  ctx.fill();
  ctx.stroke();
  ctx.beginPath();
  ctx.moveTo(-L * 0.32, 0);
  ctx.lineTo(L * 0.1, 0);
  ctx.moveTo(L * 0.1, -L * 0.18);
  ctx.quadraticCurveTo(L * 0.18, 0, L * 0.1, L * 0.18);
  ctx.stroke();
  ctx.fillStyle = "#fff";
  for (const side of [1, -1]) {
    ctx.beginPath();
    ctx.arc(L * 0.31, side * L * 0.055, L * 0.033, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.restore();
}

/** Kula piasku. */
export function drawSandball(ctx: CanvasRenderingContext2D, x: number, y: number, r: number): void {
  ctx.fillStyle = "#f2d493";
  ctx.strokeStyle = "rgba(120,78,32,0.9)";
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.arc(x, y, r * 1.15, 0, Math.PI * 2);
  ctx.fill();
  ctx.stroke();
}

/** Daleki wielbłąd na kamiennym bloku z gromadką skarabeuszy wokół. */
export function drawFarCamel(ctx: CanvasRenderingContext2D, x: number, y: number, r: number, color: string, beetles: number, time: number): void {
  ctx.fillStyle = "#c8a468";
  ctx.fillRect(x - r * 1.6, y + r * 1.2, r * 3.2, r * 0.55);
  ctx.strokeStyle = "#a8743c";
  ctx.lineWidth = Math.max(1, r * 0.3);
  ctx.beginPath();
  ctx.moveTo(x - r * 0.4, y + r * 0.6);
  ctx.lineTo(x - r * 0.4, y + r * 1.2);
  ctx.moveTo(x + r * 0.4, y + r * 0.6);
  ctx.lineTo(x + r * 0.4, y + r * 1.2);
  ctx.stroke();
  ctx.fillStyle = "#d9a86a";
  for (const [dx, dy, rx, ry] of [[-0.5, -0.1, 0.4, 0.5], [0.5, -0.1, 0.4, 0.5], [0, 0.3, 0.95, 0.65], [0, -0.75, 0.52, 0.62], [-0.55, -1.2, 0.16, 0.24], [0.55, -1.2, 0.16, 0.24]] as const) {
    ctx.beginPath();
    ctx.ellipse(x + dx * r, y + dy * r, rx * r, ry * r, 0, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.fillStyle = "#f0d3a2";
  ctx.beginPath();
  ctx.ellipse(x, y - r * 0.5, r * 0.44, r * 0.3, 0, 0, Math.PI * 2);
  ctx.fill();
  ctx.fillStyle = "#2b2118";
  for (const side of [-1, 1]) {
    ctx.beginPath();
    ctx.arc(x + side * r * 0.22, y - r * 0.92, Math.max(0.6, r * 0.09), 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.fillStyle = color;
  ctx.fillRect(x - r * 0.55, y - r * 0.2, r * 1.1, r * 0.32);
  for (let i = 0; i < Math.min(7, beetles); i += 1) {
    const a = (i / Math.max(1, Math.min(7, beetles))) * Math.PI * 2 + 0.6;
    ctx.save();
    ctx.translate(x + Math.cos(a) * r * 2.8 + Math.sin(time * 0.6 + i), y + r * 1.8 + Math.abs(Math.sin(a)) * r * 1.2);
    drawScarab(ctx, r * 1.2, Math.cos(a) > 0 ? -1 : 1, "#3fa58a", time + i, true, false);
    ctx.restore();
  }
}
