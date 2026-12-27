// SPDX-License-Identifier: LicenseRef-ABPM
/** Wygląd „drony” sceny Zatoki: nocne pole obrony z radarem, drony w miejsce statków, pociski z wież i eksplozje. */

import { seeded } from "@/shared/ocean";
import { HORIZON_Y } from "./model";

/** Tło: niebo z gwiazdami, sylwetka masztów na horyzoncie, siatka terenu w perspektywie i omiatający radar. */
export function drawDroneField(ctx: CanvasRenderingContext2D, w: number, h: number, time: number, compact: boolean): void {
  const hy = HORIZON_Y * h;
  const sky = ctx.createLinearGradient(0, 0, 0, hy);
  sky.addColorStop(0, "#05080e");
  sky.addColorStop(1, "#13283a");
  ctx.fillStyle = sky;
  ctx.fillRect(0, 0, w, hy);
  const ground = ctx.createLinearGradient(0, hy, 0, h);
  ground.addColorStop(0, "#0f2230");
  ground.addColorStop(1, "#0a121c");
  ctx.fillStyle = ground;
  ctx.fillRect(0, hy, w, h - hy);

  ctx.fillStyle = "rgba(200,225,255,0.5)";
  for (let i = 0; i < (compact ? 12 : 50); i += 1) ctx.fillRect(seeded(i + 11) * w, seeded(i + 12) * hy * 0.85, 1, 1);

  // zabudowa i maszty na horyzoncie
  ctx.fillStyle = "#070d15";
  for (let i = 0; i < 40; i += 1) {
    const x = (i / 40) * w;
    const height = hy * (0.05 + seeded(i + 21) * (i % 7 === 3 ? 0.45 : 0.16));
    const width = i % 7 === 3 ? 2 : w / 46;
    ctx.fillRect(x, hy - height, width, height);
    if (i % 7 === 3 && Math.sin(time * 2 + i) > 0.6) {
      ctx.fillStyle = "#ff5d52";
      ctx.fillRect(x - 1, hy - height - 2, 3, 3);
      ctx.fillStyle = "#070d15";
    }
  }

  // siatka terenu: linie zbiegają się na horyzoncie
  ctx.lineWidth = 1;
  ctx.strokeStyle = "rgba(94,234,212,0.13)";
  ctx.beginPath();
  for (let i = -8; i <= 8; i += 1) {
    ctx.moveTo(w / 2 + i * w * 0.02, hy);
    ctx.lineTo(w / 2 + i * w * 0.17, h);
  }
  for (let i = 1; i <= 8; i += 1) {
    const y = hy + (h - hy) * (i / 8) ** 1.8;
    ctx.moveTo(0, y);
    ctx.lineTo(w, y);
  }
  ctx.stroke();
  ctx.strokeStyle = "rgba(94,234,212,0.55)";
  ctx.beginPath();
  ctx.moveTo(0, hy);
  ctx.lineTo(w, hy);
  ctx.stroke();

  if (compact) return;
  // radar: okręgi w perspektywie i obracający się snop
  const cx = w / 2;
  const cy = hy + (h - hy) * 0.6;
  const rx = w * 0.46;
  const ry = (h - hy) * 0.46;
  ctx.strokeStyle = "rgba(94,234,212,0.14)";
  for (const k of [0.33, 0.66, 1]) {
    ctx.beginPath();
    ctx.ellipse(cx, cy, rx * k, ry * k, 0, 0, Math.PI * 2);
    ctx.stroke();
  }
  const sweep = time * 0.9;
  for (let i = 0; i < 10; i += 1) {
    ctx.fillStyle = `rgba(94,234,212,${0.09 * (1 - i / 10)})`;
    ctx.beginPath();
    ctx.moveTo(cx, cy);
    ctx.ellipse(cx, cy, rx, ry, 0, sweep - (i + 1) * 0.07, sweep - i * 0.07);
    ctx.closePath();
    ctx.fill();
  }
  ctx.font = "10px ui-monospace, monospace";
  ctx.fillStyle = "rgba(94,234,212,0.45)";
  ctx.textAlign = "left";
  for (const k of [0.33, 0.66, 1]) ctx.fillText(`${Math.round(k * 1500)} m`, cx + rx * k * 0.71 + 3, cy + ry * k * 0.71);
}

/**
 * Dron: cztery wirniki, kadłub, dioda w kolorze agenta, cień na ziemi i ramka namierzania z numerem zadania.
 * Czekający w kolejce (`flying` = false) ma stojące wirniki i nie ma ramki.
 */
export function drawDrone(ctx: CanvasRenderingContext2D, L: number, color: string, time: number, flying: boolean, lamp: boolean, tag: string, small: boolean): void {
  const s = L * 0.5;
  if (flying) {
    ctx.fillStyle = "rgba(0,0,0,0.3)";
    ctx.beginPath();
    ctx.ellipse(0, s * 1.05, s * 0.55, s * 0.12, 0, 0, Math.PI * 2);
    ctx.fill();
  }
  const arms: [number, number][] = [[-0.82, -0.3], [0.82, -0.3], [-1, 0.14], [1, 0.14]];
  ctx.strokeStyle = "#7c8ba1";
  ctx.lineWidth = Math.max(1.5, s * 0.09);
  ctx.lineCap = "round";
  ctx.beginPath();
  for (const [ax, ay] of arms) {
    ctx.moveTo(0, 0);
    ctx.lineTo(ax * s, ay * s);
  }
  ctx.stroke();
  for (const [i, [ax, ay]] of arms.entries()) {
    const x = ax * s;
    const y = ay * s - s * 0.1;
    ctx.fillStyle = "rgba(190,215,240,0.16)";
    ctx.beginPath();
    ctx.ellipse(x, y, s * 0.42, s * 0.11, 0, 0, Math.PI * 2);
    ctx.fill();
    const blade = s * 0.42 * (flying ? Math.abs(Math.sin(time * 31 + i * 1.9)) : 0.8);
    ctx.strokeStyle = "rgba(226,232,240,0.85)";
    ctx.lineWidth = 1.2;
    ctx.beginPath();
    ctx.moveTo(x - blade, y);
    ctx.lineTo(x + blade, y);
    ctx.stroke();
  }
  ctx.fillStyle = "#243041";
  ctx.strokeStyle = "#cbd5e1";
  ctx.lineWidth = 1.2;
  ctx.beginPath();
  ctx.moveTo(-s * 0.42, -s * 0.08);
  ctx.lineTo(-s * 0.18, -s * 0.25);
  ctx.lineTo(s * 0.18, -s * 0.25);
  ctx.lineTo(s * 0.42, -s * 0.08);
  ctx.lineTo(s * 0.3, s * 0.18);
  ctx.lineTo(-s * 0.3, s * 0.18);
  ctx.closePath();
  ctx.fill();
  ctx.stroke();
  ctx.fillStyle = color;
  ctx.fillRect(-s * 0.26, -s * 0.09, s * 0.52, Math.max(2, s * 0.11));
  if (flying && Math.sin(time * 6 + L) > 0) {
    ctx.beginPath();
    ctx.arc(0, s * 0.26, Math.max(1.5, s * 0.08), 0, Math.PI * 2);
    ctx.fill();
  }
  if (lamp) {
    ctx.fillStyle = "rgba(253,230,138,0.95)";
    ctx.beginPath();
    ctx.arc(0, -s * 0.38, Math.max(2, s * 0.11), 0, Math.PI * 2);
    ctx.fill();
  }
  if (!flying || small) return;
  const bx = s * 1.45;
  const by = s * 0.75;
  const c = s * 0.28;
  ctx.strokeStyle = color;
  ctx.lineWidth = 1;
  ctx.beginPath();
  for (const [sx, sy] of [[-1, -1], [1, -1], [1, 1], [-1, 1]] as const) {
    ctx.moveTo(sx * bx, sy * (by - c));
    ctx.lineTo(sx * bx, sy * by);
    ctx.lineTo(sx * (bx - c), sy * by);
  }
  ctx.stroke();
  ctx.font = "9px ui-monospace, monospace";
  ctx.textAlign = "left";
  ctx.fillStyle = "rgba(203,213,225,0.8)";
  ctx.fillText(tag, -bx, -by - 3);
}

/** Pocisk kierowany: jasna głowica z poświatą i smugą w stronę wyrzutni (`tx`, `ty`). */
export function drawMissile(ctx: CanvasRenderingContext2D, x: number, y: number, tx: number, ty: number, r: number): void {
  const len = Math.hypot(x - tx, y - ty);
  if (len > 1) {
    const k = Math.min(1, (r * 7) / len);
    const fx = x + (tx - x) * k;
    const fy = y + (ty - y) * k;
    const tail = ctx.createLinearGradient(fx, fy, x, y);
    tail.addColorStop(0, "rgba(255,170,60,0)");
    tail.addColorStop(1, "rgba(255,200,90,0.9)");
    ctx.strokeStyle = tail;
    ctx.lineWidth = r * 0.9;
    ctx.beginPath();
    ctx.moveTo(fx, fy);
    ctx.lineTo(x, y);
    ctx.stroke();
  }
  const g = ctx.createRadialGradient(x, y, 0, x, y, r * 2.4);
  g.addColorStop(0, "rgba(255,250,225,1)");
  g.addColorStop(0.4, "rgba(255,190,70,0.7)");
  g.addColorStop(1, "rgba(255,190,70,0)");
  ctx.fillStyle = g;
  ctx.beginPath();
  ctx.arc(x, y, r * 2.4, 0, Math.PI * 2);
  ctx.fill();
}

/** Wiązka zestrzeliwująca: od wieży do drona, `k` od 0 do 1 to czas trwania. */
export function drawBeam(ctx: CanvasRenderingContext2D, fx: number, fy: number, tx: number, ty: number, color: string, k: number): void {
  ctx.save();
  ctx.lineCap = "round";
  for (const [width, style, alpha] of [[9, color, 0.3], [4, color, 0.8], [1.5, "#ffffff", 1]] as const) {
    ctx.globalAlpha = alpha * Math.max(0, 1 - k * k);
    ctx.strokeStyle = style;
    ctx.lineWidth = width;
    ctx.beginPath();
    ctx.moveTo(fx, fy);
    ctx.lineTo(tx, ty);
    ctx.stroke();
  }
  ctx.globalAlpha = 1 - k;
  ctx.strokeStyle = "#ffffff";
  ctx.lineWidth = 1.5;
  ctx.beginPath();
  ctx.arc(tx, ty, 6 + k * 34, 0, Math.PI * 2);
  ctx.stroke();
  ctx.restore();
}

/** Odległa grupa agenta: kontakt na radarze (romb) z punktami dronów wokół. */
export function drawDroneFar(ctx: CanvasRenderingContext2D, x: number, y: number, r: number, color: string, drones: number, time: number): void {
  ctx.save();
  ctx.strokeStyle = color;
  ctx.lineWidth = 1.4;
  ctx.beginPath();
  ctx.moveTo(x, y - r * 1.3);
  ctx.lineTo(x + r, y);
  ctx.lineTo(x, y + r * 1.3);
  ctx.lineTo(x - r, y);
  ctx.closePath();
  ctx.stroke();
  ctx.fillStyle = color;
  ctx.fillRect(x - 1.5, y - 1.5, 3, 3);
  ctx.fillStyle = "#e2e8f0";
  for (let i = 0; i < Math.min(7, drones); i += 1) {
    const a = (i / Math.max(1, Math.min(7, drones))) * Math.PI * 2 + time * 0.5;
    ctx.fillRect(x + Math.cos(a) * r * 2.3 - 1, y + Math.sin(a) * r * 1.3 - 1, 2.2, 2.2);
  }
  ctx.restore();
}
