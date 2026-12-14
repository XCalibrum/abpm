// SPDX-License-Identifier: LicenseRef-ABPM
/** Żywa woda Zatoki: tocząca się fala z pianą, kręgi od uderzeń macek i kołysanie statków. */

import { HORIZON_Y, type Ripple, type SeaModel } from "./model";

/** Spłaszczenie kręgów na wodzie (widok z ukosa). */
const SQUASH = 0.34;

/** Kręgi są tym większe, im bliżej dołu sceny. */
const near = (y: number) => Math.min(1.2, Math.max(0.35, 0.35 + (y - HORIZON_Y) * 1.5));

const radius = (r: Ripple, w: number) => (0.012 + Math.max(0, r.t) * 0.055 * r.power) * w * near(r.y);

/** Wysokość fali w punkcie (px, ujemna w górę) i przechył, który nadaje łodzi: rozkołys plus przechodzące kręgi. */
export function ride(model: SeaModel, x: number, y: number, w: number, h: number): { lift: number; roll: number } {
  if (model.cfg.reduced || !model.cfg.effects) return { lift: 0, roll: 0 };
  const amp = 1.5 + near(y) * 3.5;
  const phase = x * w * 0.021 + y * 24 - model.now * 2.1;
  let lift = Math.sin(phase) * amp;
  let roll = Math.cos(phase) * 0.07;
  for (const r of model.ripples) {
    if (r.t < 0) continue;
    const dx = (x - r.x) * w;
    const d = Math.hypot(dx, ((y - r.y) * h) / SQUASH) - radius(r, w);
    if (Math.abs(d) > 28) continue;
    const k = Math.cos((d / 28) * (Math.PI / 2)) * (1 - r.t / r.dur) * r.power;
    lift -= k * 9;
    roll += k * 0.22 * Math.sign(dx || 1);
  }
  return { lift, roll };
}

/** Rzędy fal toczące się od horyzontu do widza: cień pod grzbietem, jasny grzbiet i piana na szczytach. */
export function drawSwells(ctx: CanvasRenderingContext2D, w: number, h: number, time: number): void {
  const top = HORIZON_Y * h;
  const rows = 11;
  const step = 16;
  for (let i = 0; i < rows; i += 1) {
    const k = ((i + time * 0.13) % rows) / rows;
    const y = top + k ** 1.6 * (h - top) * 1.04 + 4;
    const amp = 1.5 + k * 11;
    const len = 90 + k * 240;
    const id = i * 2.3;
    const fade = Math.min(1, k * 6) * Math.min(1, (1 - k) * 8);
    const height = (x: number) => Math.sin((x / len) * Math.PI * 2 + time * (1.1 + (i % 3) * 0.25) + id) * amp + Math.sin((x / len) * 14.5 - time * 2.3 + id * 3) * amp * 0.3;
    const crest = new Path2D();
    crest.moveTo(0, y + height(0));
    for (let x = step; x <= w + step; x += step) crest.lineTo(x, y + height(x));
    const body = new Path2D(crest);
    for (let x = w + step; x >= 0; x -= step) body.lineTo(x, y + height(x) * 0.4 + amp * 2.6);
    body.closePath();
    ctx.fillStyle = `rgba(3,26,48,${(0.1 + k * 0.14) * fade})`;
    ctx.fill(body);
    ctx.strokeStyle = `rgba(190,232,245,${(0.16 + k * 0.26) * fade})`;
    ctx.lineWidth = 0.8 + k * 1.8;
    ctx.stroke(crest);
    // piana: plamki tam, gdzie grzbiet jest najwyżej
    ctx.fillStyle = `rgba(255,255,255,${(0.3 + k * 0.4) * fade})`;
    for (let x = (i * 53) % 31; x < w; x += 23 + k * 20) {
      const v = height(x);
      if (v > -amp * 0.85) continue;
      const size = 1 + k * 5 * (0.5 + 0.5 * Math.sin(x + time * 3));
      ctx.beginPath();
      ctx.ellipse(x, y + v - 0.5, size * 1.8, size * 0.55, 0, 0, Math.PI * 2);
      ctx.fill();
    }
  }
}

/** Kręgi na wodzie. Warstwa nad ośmiornicami dostaje tylko bliższą połówkę, żeby woda obejmowała głowę. */
export function drawRipples(ctx: CanvasRenderingContext2D, model: SeaModel, w: number, h: number, frontHalf: boolean): void {
  for (const r of model.ripples) {
    if (r.t < 0) continue;
    const left = 1 - r.t / r.dur;
    for (let ring = 0; ring < 2; ring += 1) {
      const rx = radius(r, w) - ring * 11 * near(r.y);
      if (rx <= 2) continue;
      ctx.beginPath();
      ctx.ellipse(r.x * w, r.y * h, rx, rx * SQUASH, 0, 0, frontHalf ? Math.PI : Math.PI * 2);
      ctx.strokeStyle = `rgba(225,245,255,${left * (0.55 - ring * 0.17) * Math.min(1, r.power)})`;
      ctx.lineWidth = (3.2 - ring * 0.8) * near(r.y) * (0.5 + left * 0.5);
      ctx.stroke();
    }
  }
}

/** Woda przelewająca się przez dół ośmiornicy, żeby siedziała w morzu, a nie na nim. */
export function drawWash(ctx: CanvasRenderingContext2D, model: SeaModel, w: number, h: number, octoW: number): void {
  for (const o of model.octopi.values()) {
    if (o.dying !== null) continue;
    const y = o.y * h + octoW * 0.23;
    for (let row = 0; row < 3; row += 1) {
      const half = octoW * (0.5 - row * 0.08);
      const yy = y + row * octoW * 0.045;
      ctx.beginPath();
      for (let i = 0; i <= 16; i += 1) {
        const x = o.x * w - half + (i / 16) * half * 2;
        const v = Math.sin(i * 0.9 + model.now * (3 + row) + o.slot + row * 2) * octoW * 0.018;
        if (i === 0) ctx.moveTo(x, yy + v);
        else ctx.lineTo(x, yy + v);
      }
      ctx.strokeStyle = `rgba(215,240,252,${0.5 - row * 0.13})`;
      ctx.lineWidth = 2.6 - row * 0.6;
      ctx.stroke();
    }
  }
}
