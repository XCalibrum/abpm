// SPDX-License-Identifier: LicenseRef-ABPM
/** Wygląd „neuro” sceny Zatoki: ciemna siatka zamiast morza, statki z połączonych węzłów, świetliste pociski. */

import { seeded } from "@/shared/ocean";
import { HORIZON_Y } from "./model";

/** Kolor `#rrggbb` rozjaśniony ku bieli (ciemne barwy agentów muszą świecić na ciemnym tle), jako `r,g,b`. */
export function glowRgb(hex: string, lift = 0.4): string {
  const n = Number.parseInt(hex.replace("#", ""), 16);
  const ch = (shift: number) => Math.round(((n >> shift) & 255) * (1 - lift) + 255 * lift);
  return `${ch(16)},${ch(8)},${ch(0)}`;
}

/** Tło: granatowy gradient, siatka punktów, świecący horyzont, płynące linie danych i dryfujące cząstki. */
export function drawNeuroSea(ctx: CanvasRenderingContext2D, w: number, h: number, time: number, compact: boolean): void {
  const hy = HORIZON_Y * h;
  const bg = ctx.createLinearGradient(0, 0, 0, h);
  bg.addColorStop(0, "#050914");
  bg.addColorStop(HORIZON_Y, "#0a1630");
  bg.addColorStop(1, "#081a33");
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, w, h);
  ctx.fillStyle = "rgba(120,170,255,0.14)";
  const step = compact ? 18 : 26;
  for (let x = step / 2; x < w; x += step) for (let y = step / 2; y < h; y += step) ctx.fillRect(x, y, 1.2, 1.2);
  const glow = ctx.createLinearGradient(0, hy - 24, 0, hy + 30);
  glow.addColorStop(0, "rgba(80,140,255,0)");
  glow.addColorStop(0.45, "rgba(80,140,255,0.28)");
  glow.addColorStop(1, "rgba(80,140,255,0)");
  ctx.fillStyle = glow;
  ctx.fillRect(0, hy - 24, w, 54);
  const lines = compact ? 4 : 8;
  ctx.lineWidth = 1;
  for (let i = 0; i < lines; i += 1) {
    const k = (i + 1) / (lines + 1);
    const y0 = hy + k * (h - hy);
    ctx.strokeStyle = `rgba(90,150,255,${0.08 + k * 0.16})`;
    ctx.beginPath();
    for (let x = 0; x <= w; x += 8) {
      const y = y0 + Math.sin(x * 0.012 + time * (0.6 + k) + i) * (2 + k * 5);
      if (x === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
    ctx.stroke();
  }
  const dots = compact ? 14 : 36;
  for (let i = 0; i < dots; i += 1) {
    const speed = 0.012 + seeded(i + 1) * 0.02;
    const x = ((time * speed + seeded(i + 2)) % 1) * w;
    const y = hy + (0.1 + seeded(i + 3) * 0.85) * (h - hy);
    ctx.fillStyle = `rgba(150,200,255,${0.25 + 0.3 * Math.sin(time * 1.5 + i)})`;
    ctx.beginPath();
    ctx.arc(x, y, 1 + seeded(i + 4) * 1.4, 0, Math.PI * 2);
    ctx.fill();
  }
}

const HULL: [number, number][] = [[-0.5, -0.02], [-0.3, 0.1], [0.3, 0.1], [0.5, -0.02]];
const DECK: [number, number][] = [[-0.3, -0.06], [0.3, -0.06]];
const MAST: [number, number][] = [[0, -0.06], [0, -0.34], [0, -0.66]];
const SAIL: [number, number][] = [[0.42, -0.1], [0.28, -0.3]];

/** Statek jako konstelacja: kadłub, pokład, maszt i żagiel z węzłów połączonych liniami, za rufą ślad z punktów. */
export function drawNeuroShip(ctx: CanvasRenderingContext2D, L: number, dir: 1 | -1, rgb: string, time: number, moving: boolean, lamp: boolean): void {
  ctx.save();
  ctx.scale(dir, 1);
  const P = (p: [number, number]) => [p[0] * L, p[1] * L] as const;
  const line = (pts: [number, number][], alpha = 0.8) => {
    ctx.strokeStyle = `rgba(${rgb},${alpha})`;
    ctx.beginPath();
    pts.forEach((p, i) => {
      const [x, y] = P(p);
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.stroke();
  };
  if (moving) {
    for (let i = 1; i <= 7; i += 1) {
      ctx.fillStyle = `rgba(${rgb},${0.5 - i * 0.065})`;
      ctx.beginPath();
      ctx.arc(-L * (0.5 + i * 0.16), L * 0.04 + Math.sin(time * 5 + i) * L * 0.012, Math.max(1, L * 0.03 - i * 0.2), 0, Math.PI * 2);
      ctx.fill();
    }
  }
  ctx.lineWidth = Math.max(1, L * 0.018);
  ctx.lineJoin = "round";
  line([...HULL, HULL[0]!]);
  line(DECK, 0.6);
  line([...MAST], 0.9);
  line([MAST[2]!, SAIL[0]!, MAST[0]!], 0.8);
  line([MAST[2]!, [-0.34, -0.12], MAST[0]!], 0.55);
  ctx.fillStyle = `rgba(${rgb},0.1)`;
  ctx.beginPath();
  ctx.moveTo(...P(MAST[2]!));
  ctx.lineTo(...P(SAIL[0]!));
  ctx.lineTo(...P(MAST[0]!));
  ctx.closePath();
  ctx.fill();
  const nodes = [...HULL, ...DECK, ...MAST, ...SAIL, [-0.34, -0.12] as [number, number]];
  nodes.forEach((p, i) => {
    const [x, y] = P(p);
    const tw = 0.65 + 0.35 * Math.sin(time * 2.4 + i * 1.3);
    const g = ctx.createRadialGradient(x, y, 0, x, y, L * 0.06);
    g.addColorStop(0, `rgba(${rgb},${0.9 * tw})`);
    g.addColorStop(1, `rgba(${rgb},0)`);
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.arc(x, y, L * 0.06, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = `rgba(255,255,255,${0.7 * tw})`;
    ctx.beginPath();
    ctx.arc(x, y, Math.max(1, L * 0.014), 0, Math.PI * 2);
    ctx.fill();
  });
  if (lamp) {
    const [x, y] = P(MAST[2]!);
    ctx.fillStyle = "rgba(255,240,170,0.95)";
    ctx.beginPath();
    ctx.arc(x, y, Math.max(2, L * 0.035), 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.restore();
}

/** Pocisk jako świetlisty punkt z poświatą. */
export function drawNeuroBall(ctx: CanvasRenderingContext2D, x: number, y: number, r: number): void {
  const g = ctx.createRadialGradient(x, y, 0, x, y, r * 3.2);
  g.addColorStop(0, "rgba(220,245,255,0.95)");
  g.addColorStop(0.35, "rgba(90,200,255,0.55)");
  g.addColorStop(1, "rgba(90,200,255,0)");
  ctx.fillStyle = g;
  ctx.beginPath();
  ctx.arc(x, y, r * 3.2, 0, Math.PI * 2);
  ctx.fill();
}

/** Odległa grupa agenta: świecący węzeł z mikro siatką i punktami statków. */
export function drawNeuroFar(ctx: CanvasRenderingContext2D, x: number, y: number, r: number, rgb: string, ships: number, time: number): void {
  const pts: [number, number][] = [];
  for (let i = 0; i < 6; i += 1) {
    const a = (i / 6) * Math.PI * 2 + time * 0.2;
    pts.push([x + Math.cos(a) * r * 1.6, y + Math.sin(a) * r * 1.2]);
  }
  ctx.strokeStyle = `rgba(${rgb},0.4)`;
  ctx.lineWidth = 1;
  pts.forEach(([px, py], i) => {
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.lineTo(px, py);
    const [nx, ny] = pts[(i + 1) % pts.length]!;
    ctx.lineTo(nx, ny);
    ctx.stroke();
  });
  const g = ctx.createRadialGradient(x, y, 0, x, y, r * 2);
  g.addColorStop(0, `rgba(${rgb},0.95)`);
  g.addColorStop(1, `rgba(${rgb},0)`);
  ctx.fillStyle = g;
  ctx.beginPath();
  ctx.arc(x, y, r * 2, 0, Math.PI * 2);
  ctx.fill();
  for (let i = 0; i < Math.min(7, ships); i += 1) {
    const [px, py] = pts[i % pts.length]!;
    ctx.fillStyle = "rgba(255,255,255,0.85)";
    ctx.fillRect(px - 1, py - 1, 2.2, 2.2);
  }
}
