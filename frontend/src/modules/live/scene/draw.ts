// SPDX-License-Identifier: LicenseRef-ABPM
/** Rysowanie sceny Zatoki na canvasie: morze, horyzont, statki, łucznicy, pociski i cząstki (bez zewnętrznych obrazów). */

import { AVATAR_HEX } from "@/modules/agents/AgentAvatar";
import type { AvatarColor } from "@/modules/agents/agentsApi";
import type { LiveAvatar } from "@/shared/live";
import { queueSpot, type Projectile, type SeaModel, type Ship } from "./model";

export const HORIZON_Y = 0.215;

export interface DrawLabels {
  agentsAway: (n: number) => string;
  shipsAway: (n: number) => string;
  queue: (n: number) => string;
}

export function agentColor(avatar: LiveAvatar | undefined): string {
  const c = avatar?.color as AvatarColor | undefined;
  return (c && AVATAR_HEX[c]) || AVATAR_HEX.blue;
}

function resolveColor(model: SeaModel, color: string): string {
  if (!color.startsWith("agent:")) return color;
  const id = color.slice(6);
  const o = model.octopi.get(id) ?? model.fading.find((f) => f.agentId === id);
  return agentColor(o?.avatar);
}

function sea(ctx: CanvasRenderingContext2D, w: number, h: number, time: number): void {
  const hy = HORIZON_Y * h;
  const sky = ctx.createLinearGradient(0, 0, 0, hy);
  sky.addColorStop(0, "#8fc4ee");
  sky.addColorStop(1, "#d9eefc");
  ctx.fillStyle = sky;
  ctx.fillRect(0, 0, w, hy);
  const water = ctx.createLinearGradient(0, hy, 0, h);
  water.addColorStop(0, "#2a7fb5");
  water.addColorStop(0.45, "#17608f");
  water.addColorStop(1, "#0a3459");
  ctx.fillStyle = water;
  ctx.fillRect(0, hy, w, h - hy);
  ctx.strokeStyle = "rgba(255,255,255,0.13)";
  ctx.lineWidth = 1.2;
  for (let row = 0; row < 9; row += 1) {
    const y = hy + ((row + 1) / 9) ** 1.4 * (h - hy);
    ctx.beginPath();
    for (let x = 0; x <= w; x += 14) {
      const yy = y + Math.sin(x * 0.02 + time * (0.6 + row * 0.07) + row) * (1.5 + row * 0.5);
      if (x === 0) ctx.moveTo(x, yy);
      else ctx.lineTo(x, yy);
    }
    ctx.stroke();
  }
}

function drawShip(ctx: CanvasRenderingContext2D, s: Ship, w: number, h: number, scale: number, color: string, time: number): void {
  // niska i szeroka scena czatu: bez ograniczenia wysokością maszt wystawałby ponad górną krawędź
  const size = Math.min(Math.max(30, w * 0.052), h * 0.36) * scale * (s.small ? 0.72 : 1);
  ctx.save();
  ctx.globalAlpha = s.alpha;
  ctx.translate(s.x * w, s.y * h);
  ctx.rotate(s.tilt);
  // kadłub
  ctx.fillStyle = "#6b4423";
  ctx.beginPath();
  ctx.moveTo(-size * 0.5, -size * 0.1);
  ctx.lineTo(size * 0.5, -size * 0.1);
  ctx.lineTo(size * 0.36, size * 0.18);
  ctx.lineTo(-size * 0.36, size * 0.18);
  ctx.closePath();
  ctx.fill();
  ctx.fillStyle = color;
  ctx.fillRect(-size * 0.46, -size * 0.1, size * 0.92, size * 0.05);
  // maszt i żagiel
  ctx.strokeStyle = "#3b2a1a";
  ctx.lineWidth = Math.max(1.5, size * 0.04);
  ctx.beginPath();
  ctx.moveTo(0, -size * 0.1);
  ctx.lineTo(0, -size * 0.62);
  ctx.stroke();
  ctx.fillStyle = "#f6f1e3";
  ctx.beginPath();
  ctx.moveTo(size * 0.04, -size * 0.6);
  ctx.quadraticCurveTo(size * 0.34, -size * 0.38, size * 0.04, -size * 0.18);
  ctx.closePath();
  ctx.fill();
  ctx.fillStyle = color;
  ctx.beginPath();
  ctx.moveTo(0, -size * 0.64);
  ctx.lineTo(-size * 0.2, -size * 0.58);
  ctx.lineTo(0, -size * 0.52);
  ctx.closePath();
  ctx.fill();
  // łucznicy (prosta sylwetka z łukiem), napięty łuk przy myśleniu
  const drawn = time < s.aimUntil;
  const archers = s.small ? 2 : 3;
  ctx.strokeStyle = "#2a2018";
  ctx.fillStyle = "#2a2018";
  ctx.lineWidth = Math.max(1, size * 0.025);
  for (let i = 0; i < archers; i += 1) {
    const ax = (-0.3 + (i * 0.6) / Math.max(1, archers - 1) - (archers === 2 ? 0 : 0)) * size * 0.8 - size * 0.04;
    ctx.beginPath();
    ctx.arc(ax, -size * 0.2, size * 0.035, 0, Math.PI * 2);
    ctx.fill();
    ctx.beginPath();
    ctx.moveTo(ax, -size * 0.16);
    ctx.lineTo(ax, -size * 0.09);
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(ax + size * 0.045, -size * 0.14, size * 0.06, -Math.PI / 2.2, Math.PI / 2.2);
    ctx.stroke();
    if (drawn) {
      ctx.beginPath();
      ctx.moveTo(ax + size * 0.045 + size * 0.025, -size * 0.14 - size * 0.055);
      ctx.lineTo(ax - size * 0.01, -size * 0.14);
      ctx.lineTo(ax + size * 0.045 + size * 0.025, -size * 0.14 + size * 0.055);
      ctx.stroke();
    }
  }
  if (s.phase === "burn") {
    ctx.fillStyle = "rgba(255,110,40,0.55)";
    ctx.beginPath();
    ctx.ellipse(0, -size * 0.2, size * 0.3, size * 0.32, 0, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.restore();
}

function drawProjectile(ctx: CanvasRenderingContext2D, p: Projectile, w: number, h: number): void {
  const k = p.state === "flying" ? Math.min(1, p.t / p.dur) : 1;
  const x = (p.sx + (p.ex - p.sx) * k) * w;
  const y = (p.sy + (p.ey - p.sy) * k - Math.sin(k * Math.PI) * p.arc) * h;
  if (p.kind === "arrow") {
    const k2 = Math.max(0, k - 0.06);
    const tx = (p.sx + (p.ex - p.sx) * k2) * w;
    const ty = (p.sy + (p.ey - p.sy) * k2 - Math.sin(k2 * Math.PI) * p.arc) * h;
    ctx.strokeStyle = "#f4ead0";
    ctx.lineWidth = 1.6;
    ctx.beginPath();
    ctx.moveTo(tx, ty);
    ctx.lineTo(x, y);
    ctx.stroke();
    return;
  }
  const r = Math.max(3, w * 0.0055);
  if (p.state === "pending") {
    const glow = 0.5 + 0.5 * Math.sin(performance.now() / 160);
    ctx.fillStyle = `rgba(255,214,102,${0.25 + glow * 0.25})`;
    ctx.beginPath();
    ctx.arc(x, y, r * 2.2, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.fillStyle = "#1c1c20";
  ctx.beginPath();
  ctx.arc(x, y, r, 0, Math.PI * 2);
  ctx.fill();
}

/** Odległa bitwa: miniaturowa ośmiornica z mgiełką, drobne statki wokół i plakietka z liczbą statków. */
function drawFar(ctx: CanvasRenderingContext2D, model: SeaModel, w: number, h: number, time: number): void {
  for (const a of model.horizon()) {
    const k = a.scale;
    const x = a.x * w;
    const y = a.y * h;
    const r = Math.max(5, w * 0.011) * k;
    const fog = 0.55 + 0.45 * k;
    ctx.save();
    ctx.globalAlpha = fog;
    ctx.fillStyle = agentColor(a.avatar);
    ctx.beginPath();
    ctx.ellipse(x, y, r, r * 1.15, 0, 0, Math.PI * 2);
    ctx.fill();
    for (let i = -1; i <= 1; i += 1) {
      ctx.fillRect(x + i * r * 0.6 - r * 0.12, y + r * 0.6, r * 0.24, r * 0.9);
    }
    ctx.fillStyle = "#fff";
    ctx.fillRect(x - r * 0.45, y - r * 0.2, r * 0.3, r * 0.3);
    ctx.fillRect(x + r * 0.15, y - r * 0.2, r * 0.3, r * 0.3);
    const dots = Math.min(7, Math.round(a.shown));
    for (let i = 0; i < dots; i += 1) {
      const ang = (i / Math.max(1, dots)) * Math.PI * 2 + 0.6;
      const sx = x + Math.cos(ang) * r * 2.6 + Math.sin(time * 0.6 + i) * 0.8;
      const sy = y + Math.abs(Math.sin(ang)) * r * 1.5 + r * 0.6;
      ctx.fillStyle = "#4a3320";
      ctx.fillRect(sx - r * 0.4, sy, r * 0.8, r * 0.28);
      ctx.fillStyle = "#f6f1e3";
      ctx.beginPath();
      ctx.moveTo(sx, sy);
      ctx.lineTo(sx, sy - r * 0.8);
      ctx.lineTo(sx + r * 0.5, sy - r * 0.1);
      ctx.closePath();
      ctx.fill();
    }
    ctx.restore();
    // plakietka z liczbą aktywnych statków (obrys dla czytelności na jasnym i ciemnym tle)
    const since = time - a.bumpAt;
    const pulse = since < 0.6 ? 1 + (0.6 - since) * 0.7 : 1;
    const label = `×${Math.round(a.shown)}`;
    ctx.save();
    ctx.font = `700 ${Math.max(10, 11 * (0.7 + k * 0.4)) * pulse}px system-ui, sans-serif`;
    ctx.textAlign = "center";
    ctx.lineJoin = "round";
    ctx.lineWidth = 3;
    ctx.strokeStyle = "rgba(8,24,44,0.85)";
    ctx.fillStyle = since < 0.6 ? "#ffe066" : "#ffffff";
    ctx.strokeText(label, x, y - r * 1.5);
    ctx.fillText(label, x, y - r * 1.5);
    ctx.restore();
  }
}

function mapText(ctx: CanvasRenderingContext2D, text: string, x: number, y: number, size: number, align: CanvasTextAlign): void {
  ctx.save();
  ctx.font = `italic 700 ${size}px Georgia, serif`;
  ctx.textAlign = align;
  ctx.lineJoin = "round";
  ctx.lineWidth = 4;
  ctx.strokeStyle = "rgba(8,24,44,0.75)";
  ctx.fillStyle = "#fff6d8";
  ctx.strokeText(text, x, y);
  ctx.fillText(text, x, y);
  ctx.restore();
}

export function drawScene(ctx: CanvasRenderingContext2D, model: SeaModel, w: number, h: number, labels: DrawLabels, time: number): void {
  ctx.clearRect(0, 0, w, h);
  sea(ctx, w, h, time);
  const counts = model.counts();
  if (!model.cfg.conversationId) {
    drawFar(ctx, model, w, h, time);
    const size = Math.max(13, Math.min(24, w * 0.02));
    if (counts.horizonAgents > 0) {
      mapText(ctx, labels.agentsAway(Math.round(model.shown.agents)), w * 0.015, HORIZON_Y * h - 6, size, "left");
      mapText(ctx, labels.shipsAway(Math.round(model.shown.ships)), w * 0.985, HORIZON_Y * h - 6, size, "right");
    }
    if (counts.queued > 0) mapText(ctx, labels.queue(Math.round(model.shown.queued)), w * 0.5, (queueSpot(0).y - 0.035) * h, Math.max(11, size * 0.7), "center");
  }
  const ships = [...model.ships.values()].filter((s) => s.near).sort((p, q) => p.y - q.y);
  for (const s of ships) {
    const o = model.octopi.get(s.agentId);
    drawShip(ctx, s, w, h, s.phase === "queued" ? 0.7 : 1, agentColor(o?.avatar ?? model.fading.find((f) => f.agentId === s.agentId)?.avatar), model.now);
  }
  for (const b of model.boats) {
    const k = Math.min(1, b.t / b.dur);
    const x = (b.sx + (b.ex - b.sx) * k) * w;
    const y = (b.sy + (b.ey - b.sy) * k) * h + Math.sin(time * 6) * 1.5;
    ctx.fillStyle = "#8b5a2b";
    ctx.beginPath();
    ctx.ellipse(x, y, w * 0.012, w * 0.005, 0, 0, Math.PI);
    ctx.fill();
    ctx.fillStyle = "#2a2018";
    ctx.beginPath();
    ctx.arc(x, y - w * 0.006, w * 0.003, 0, Math.PI * 2);
    ctx.fill();
  }
  for (const p of model.projectiles) drawProjectile(ctx, p, w, h);
  for (const p of model.particles) {
    const k = p.life / p.max;
    ctx.globalAlpha = Math.max(0, p.kind === "smoke" ? k * 0.4 : p.kind === "splash" || p.kind === "fountain" ? k * 0.75 : k);
    ctx.fillStyle = resolveColor(model, p.color);
    const grow = p.kind === "smoke" ? 1.1 - k * 0.4 : p.kind === "flash" ? 0.5 + (1 - k) * 0.6 : p.kind === "splash" || p.kind === "fountain" ? 0.4 : 0.5;
    const r = Math.max(1.5, p.size * w * grow);
    ctx.beginPath();
    ctx.arc(p.x * w, p.y * h, r, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.globalAlpha = 1;
}
