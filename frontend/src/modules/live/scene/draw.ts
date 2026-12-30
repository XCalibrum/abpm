// SPDX-License-Identifier: LicenseRef-ABPM
/** Rysowanie sceny Zatoki na canvasie: niebo, morze, szkunery, pociski i cząstki (bez zewnętrznych obrazów, wygląd z `shared/ocean`). */

import { AVATAR_HEX } from "@/modules/agents/AgentAvatar";
import type { AvatarColor } from "@/modules/agents/agentsApi";
import type { LiveAvatar } from "@/shared/live";
import { DAY, drawFishShadow, drawOpenSea, drawShip as drawOceanShip, drawSky, seeded } from "@/shared/ocean";
import { drawBeam, drawDrone, drawDroneFar, drawDroneField, drawMissile } from "./drones";
import { drawFarPenguin, drawFish, drawIceSea, drawSnowball } from "./ice";
import { HORIZON_Y, type Projectile, type SeaModel, type Ship } from "./model";
import { drawNeuroBall, drawNeuroFar, drawNeuroShip, drawNeuroSea, glowRgb } from "./neuro";
import { drawRipples, drawSwells, drawWash, ride } from "./water";

/** Odcień skóry ośmiornicy dla koloru agenta. */
export const SEA_HUE: Record<AvatarColor, number> = { blue: 215, teal: 175, green: 125, amber: 40, orange: 20, red: 2, pink: 330, violet: 270 };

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

/** Pogodne morze z góry: niebo ze słońcem, powierzchnia z falami i odblaskiem, cienie ryb pod wodą. */
function sea(ctx: CanvasRenderingContext2D, w: number, h: number, time: number, compact: boolean, swells: boolean): void {
  const hy = HORIZON_Y * h;
  drawSky(ctx, w, hy, DAY, time);
  // przy toczących się falach drobnych grzbietów wystarczy mniej
  drawOpenSea(ctx, w, h, hy, DAY, time, swells || compact ? 0.45 : 1);
  if (swells) drawSwells(ctx, w, h, time);
  // cienie ryb krążących pod powierzchnią
  const fish = compact ? 3 : 7;
  for (let i = 0; i < fish; i += 1) {
    const speed = 0.018 + seeded(i + 1) * 0.02;
    const dir = seeded(i + 2) > 0.5 ? 1 : -1;
    const k = (time * speed + seeded(i + 3)) % 1.2;
    const x = (dir === 1 ? k - 0.1 : 1.1 - k) * w;
    const y = hy + (0.25 + seeded(i + 4) * 0.7) * (h - hy) + Math.sin(time * 0.7 + i) * 6;
    const len = (14 + seeded(i + 5) * 26) * (0.5 + (y - hy) / (h - hy));
    drawFishShadow(ctx, x, y, len, dir === 1 ? 0 : Math.PI, time, 0.16);
  }
}

/** Kilwater: spieniona smuga za rufą i biała linia przy kadłubie. */
function wake(ctx: CanvasRenderingContext2D, L: number, dir: number, moving: boolean, time: number): void {
  ctx.save();
  ctx.scale(dir, 1);
  ctx.fillStyle = "rgba(255,255,255,0.55)";
  ctx.beginPath();
  ctx.ellipse(0, L * 0.005, L * 0.52, L * 0.025, 0, 0, Math.PI * 2);
  ctx.fill();
  if (moving) {
    const g = ctx.createLinearGradient(-L * 0.5, 0, -L * 1.6, 0);
    g.addColorStop(0, "rgba(255,255,255,0.5)");
    g.addColorStop(1, "rgba(255,255,255,0)");
    ctx.fillStyle = g;
    const flick = Math.sin(time * 8) * L * 0.006;
    ctx.beginPath();
    ctx.moveTo(-L * 0.48, -L * 0.012);
    ctx.lineTo(-L * 1.6, -L * 0.05 - flick);
    ctx.lineTo(-L * 1.6, L * 0.06 + flick);
    ctx.lineTo(-L * 0.48, L * 0.03);
    ctx.closePath();
    ctx.fill();
  }
  ctx.restore();
}

/** Perspektywa: przy horyzoncie statek jest mały, blisko dołu duży. */
const depth = (y: number) => Math.min(1.25, Math.max(0.45, 0.45 + (y - HORIZON_Y) * 1.6));

const shipSize = (s: Ship, w: number, h: number, compact: boolean) => Math.min(Math.max(30, w * 0.052), h * 0.36) * (compact ? 1 : depth(s.y)) * (s.small ? 0.72 : 1);

/** Czy statek płynie przed ośmiornicami, które zasłania (wtedy rysuje go warstwa nad nimi). */
export function inFront(model: SeaModel, s: Ship, w: number, h: number, octoW: number): boolean {
  if (model.cfg.look === "drones") return true; // drony latają nad wieżami
  if (model.cfg.conversationId || s.phase === "strike") return false;
  const reach = octoW * 0.45 + shipSize(s, w, h, false) * 0.5;
  let front = false;
  for (const o of model.octopi.values()) {
    if (Math.abs(s.x - o.x) * w > reach || Math.abs(s.y - o.y) * h > octoW * 0.62) continue;
    if (s.y <= o.y) return false;
    front = true;
  }
  return front;
}

function drawShip(ctx: CanvasRenderingContext2D, s: Ship, w: number, h: number, compact: boolean, color: string, time: number, dir: 1 | -1, wave: { lift: number; roll: number }, look: SeaModel["cfg"]["look"]): void {
  // niska i szeroka scena czatu: bez ograniczenia wysokością maszt wystawałby ponad górną krawędź
  const size = shipSize(s, w, h, compact);
  const L = size * (look === "drones" && s.phase === "queued" ? 0.62 : 0.95);
  ctx.save();
  ctx.globalAlpha = s.alpha;
  ctx.translate(s.x * w, s.y * h + size * 0.06 + wave.lift);
  ctx.rotate(s.tilt + wave.roll);
  if (look === "drones") drawDrone(ctx, L, color, time + s.bornAt, s.phase !== "queued", time < s.aimUntil, s.runId.slice(-4).toUpperCase(), s.small || s.phase === "sink" || s.phase === "burn");
  else if (look === "penguins") drawFish(ctx, L, dir, color, time + s.bornAt, s.phase === "sail" || s.phase === "leave", time < s.aimUntil);
  else if (look === "neuro") drawNeuroShip(ctx, L, dir, glowRgb(color), time, s.phase === "sail" || s.phase === "leave", time < s.aimUntil);
  else {
    wake(ctx, L, dir, s.phase === "sail" || s.phase === "leave", time);
    drawOceanShip(ctx, "schooner", 0, 0, L, { dir, accent: color, lamp: time < s.aimUntil, roll: Math.sin(time * 1.1 + s.bornAt) * 0.025, time });
  }
  if (s.phase === "burn") {
    const g = ctx.createRadialGradient(0, -L * 0.25, 0, 0, -L * 0.25, L * 0.45);
    g.addColorStop(0, "rgba(255,170,60,0.75)");
    g.addColorStop(0.5, "rgba(230,80,20,0.35)");
    g.addColorStop(1, "rgba(230,80,20,0)");
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.arc(0, -L * 0.25, L * 0.45, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.restore();
}

/** Stała dla kuli liczba z [0, 1): kolejne id i mnożniki dają rozrzucone wartości. */
const scatter = (id: number, k: number) => (id * k) % 1;

/**
 * Orbita kuli czekającej na wynik narzędzia (`waited` sekund po doleceniu), w pikselach. Każda kula ma własny
 * promień, wysokość, nachylenie, tempo i kierunek, więc wiele naraz to rój, a nie jeden pierścień.
 * `depth` od -1 (za ośmiornicą) do 1 (przed nią).
 */
export function orbit(p: Projectile, waited: number, w: number, h: number, octoW: number): { x: number; y: number; depth: number } {
  const rx = octoW * (0.3 + 0.5 * scatter(p.id, 0.618034));
  const ry = rx * (0.15 + 0.3 * scatter(p.id, 0.414214));
  const tilt = (scatter(p.id, 0.732051) - 0.5) * 1.1;
  const speed = (1.1 + 1.7 * scatter(p.id, 0.236068)) * (p.id % 2 ? 1 : -1);
  const angle = scatter(p.id, 0.302776) * Math.PI * 2 + waited * speed;
  const ox = Math.cos(angle) * rx;
  const oy = Math.sin(angle) * ry;
  // z miejsca, w którym doleciała, rozpędza się na orbitę
  const k = Math.min(1, Math.max(0, waited / 0.6));
  const ease = k * k * (3 - 2 * k);
  const cy = p.ey * h + octoW * (scatter(p.id, 0.645751) * 0.5 - 0.25);
  return {
    x: p.ex * w + (ox * Math.cos(tilt) - oy * Math.sin(tilt)) * ease,
    y: p.ey * h + (cy - p.ey * h + ox * Math.sin(tilt) + oy * Math.cos(tilt)) * ease,
    depth: Math.sin(angle) * ease,
  };
}

function drawBall(ctx: CanvasRenderingContext2D, x: number, y: number, r: number, neuro = false): void {
  if (neuro) {
    drawNeuroBall(ctx, x, y, r);
    return;
  }
  ctx.fillStyle = "#1c1c20";
  ctx.beginPath();
  ctx.arc(x, y, r, 0, Math.PI * 2);
  ctx.fill();
}

function drawProjectile(ctx: CanvasRenderingContext2D, p: Projectile, w: number, h: number, octoW: number, look: SeaModel["cfg"]["look"]): void {
  const neuro = look === "neuro";
  const drones = look === "drones";
  const k = p.state === "flying" ? Math.min(1, p.t / p.dur) : 1;
  const x = (p.sx + (p.ex - p.sx) * k) * w;
  const y = (p.sy + (p.ey - p.sy) * k - Math.sin(k * Math.PI) * p.arc) * h;
  if (p.kind === "arrow") {
    const k2 = Math.max(0, k - 0.06);
    const tx = (p.sx + (p.ex - p.sx) * k2) * w;
    const ty = (p.sy + (p.ey - p.sy) * k2 - Math.sin(k2 * Math.PI) * p.arc) * h;
    ctx.strokeStyle = look === "penguins" ? "#dff1ff" : drones ? "#5eead4" : neuro ? "rgba(140,220,255,0.9)" : "#f4ead0";
    ctx.lineWidth = drones ? 2.2 : 1.6;
    ctx.beginPath();
    ctx.moveTo(tx, ty);
    ctx.lineTo(x, y);
    ctx.stroke();
    return;
  }
  const r = Math.max(3, w * 0.0055);
  if (p.state !== "pending") {
    if (drones) drawMissile(ctx, x, y, p.sx * w, p.sy * h, r);
    else if (look === "penguins") drawSnowball(ctx, x, y, r);
    else drawBall(ctx, x, y, r, neuro);
    return;
  }
  const waited = p.t - p.dur;
  // w stylu `drones` pocisk krąży ciaśniej, wokół drona
  const ring = drones ? octoW * 0.5 : octoW;
  const at = orbit(p, waited, w, h, ring);
  if (drones) {
    const past = orbit(p, waited - 0.12, w, h, ring);
    drawMissile(ctx, at.x, at.y, past.x, past.y, r * (0.8 + 0.15 * at.depth));
    return;
  }
  const size = r * (0.85 + 0.2 * at.depth); // z tyłu mniejsza i bledsza
  const alpha = 0.8 + 0.2 * at.depth;
  ctx.fillStyle = "#eef6ff";
  for (let i = 3; i >= 1; i -= 1) {
    const past = orbit(p, waited - i * 0.07, w, h, octoW);
    ctx.globalAlpha = alpha * (0.4 - i * 0.1);
    ctx.beginPath();
    ctx.arc(past.x, past.y, size * (0.8 - i * 0.15), 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.globalAlpha = alpha;
  if (look === "penguins") drawSnowball(ctx, at.x, at.y, size);
  else drawBall(ctx, at.x, at.y, size, neuro);
  ctx.globalAlpha = 1;
}

function drawFarLabel(ctx: CanvasRenderingContext2D, a: { shown: number; bumpAt: number }, x: number, y: number, k: number, time: number): void {
  if (Math.round(a.shown) < 1) return;
  const since = time - a.bumpAt;
  const pulse = since < 0.6 ? 1 + (0.6 - since) * 0.7 : 1;
  ctx.save();
  ctx.font = `700 ${Math.max(10, 11 * (0.7 + k * 0.4)) * pulse}px system-ui, sans-serif`;
  ctx.textAlign = "center";
  ctx.lineJoin = "round";
  ctx.lineWidth = 3;
  ctx.strokeStyle = "rgba(8,24,44,0.85)";
  ctx.fillStyle = since < 0.6 ? "#ffe066" : "#ffffff";
  ctx.strokeText(`×${Math.round(a.shown)}`, x, y);
  ctx.fillText(`×${Math.round(a.shown)}`, x, y);
  ctx.restore();
}

/** Odległa bitwa: miniaturowa ośmiornica z mgiełką, drobne statki wokół i plakietka z liczbą statków. */
function drawFar(ctx: CanvasRenderingContext2D, model: SeaModel, w: number, h: number, time: number): void {
  for (const a of model.horizon()) {
    const k = a.scale;
    const x = a.x * w;
    const y = a.y * h;
    const r = Math.max(5, w * 0.011) * k;
    const fog = 0.55 + 0.45 * k;
    if (model.cfg.look === "drones") {
      drawDroneFar(ctx, x, y, r, agentColor(a.avatar), Math.round(a.shown), time);
      drawFarLabel(ctx, a, x, y - r * 1.7, k, time);
      continue;
    }
    if (model.cfg.look === "penguins") {
      drawFarPenguin(ctx, x, y, r, agentColor(a.avatar), Math.round(a.shown), time);
      drawFarLabel(ctx, a, x, y - r * 1.8, k, time);
      continue;
    }
    if (model.cfg.look === "neuro") {
      drawNeuroFar(ctx, x, y, r, glowRgb(agentColor(a.avatar)), Math.round(a.shown), time);
      drawFarLabel(ctx, a, x, y - r * 1.5, k, time);
      continue;
    }
    ctx.save();
    ctx.globalAlpha = fog;
    const skin = `hsl(${SEA_HUE[(a.avatar.color as AvatarColor) ?? "blue"] ?? SEA_HUE.blue}, 44%, 38%)`;
    ctx.fillStyle = skin;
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
    if (Math.round(a.shown) < 1) continue;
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

function fleet(ctx: CanvasRenderingContext2D, model: SeaModel, w: number, h: number, octoW: number, front: boolean): void {
  const compact = !!model.cfg.conversationId;
  const ships = [...model.ships.values()].filter((s) => s.near && inFront(model, s, w, h, octoW) === front).sort((p, q) => p.y - q.y);
  for (const s of ships) {
    const o = model.octopi.get(s.agentId);
    const dir = s.phase === "leave" ? 1 : o && o.x < s.x ? -1 : 1;
    const look = model.cfg.look ?? "sea";
    const hover = { lift: Math.sin(model.now * 1.4 + s.bornAt) * (look === "drones" ? 3 : 1.5), roll: 0 };
    drawShip(ctx, s, w, h, compact, agentColor(o?.avatar ?? model.fading.find((f) => f.agentId === s.agentId)?.avatar), model.now, dir, look === "sea" ? ride(model, s.x, s.y, w, h) : hover, look);
  }
}

/** Wiązka z wieży do drona w chwili zestrzelenia. */
function beams(ctx: CanvasRenderingContext2D, model: SeaModel, w: number, h: number, octoW: number): void {
  for (const s of model.ships.values()) {
    const o = model.octopi.get(s.agentId);
    if (!o || !s.near) continue;
    const k = s.phase === "strike" ? s.t * 0.6 : s.phase === "sink" ? 0.22 + s.t * 2 : 1;
    if (k >= 1) continue;
    drawBeam(ctx, o.x * w, o.y * h - octoW * 0.1, s.x * w, s.y * h, agentColor(o.avatar), k);
  }
}

/** Warstwa pod ośmiornicami (morze, odległe bitwy, statki za nimi). */
export function drawScene(ctx: CanvasRenderingContext2D, model: SeaModel, w: number, h: number, time: number, octoW: number): void {
  ctx.clearRect(0, 0, w, h);
  const look = model.cfg.look ?? "sea";
  if (look === "neuro") drawNeuroSea(ctx, w, h, time, !!model.cfg.conversationId);
  else if (look === "drones") drawDroneField(ctx, w, h, time, !!model.cfg.conversationId);
  else if (look === "penguins") drawIceSea(ctx, w, h, time, !!model.cfg.conversationId);
  else sea(ctx, w, h, time, !!model.cfg.conversationId, model.cfg.effects && !model.cfg.reduced);
  if (!model.cfg.conversationId) drawFar(ctx, model, w, h, time);
  if (look === "sea") drawRipples(ctx, model, w, h, false);
  fleet(ctx, model, w, h, octoW, false);
}

/** Warstwa nad ośmiornicami: statki przed nimi, szalupy, pociski i cząstki. */
export function drawFront(ctx: CanvasRenderingContext2D, model: SeaModel, w: number, h: number, time: number, octoW: number): void {
  ctx.clearRect(0, 0, w, h);
  const look = model.cfg.look ?? "sea";
  const neuro = look === "neuro";
  if (look === "sea" && model.cfg.effects && !model.cfg.reduced) drawWash(ctx, model, w, h, octoW);
  if (look === "sea") drawRipples(ctx, model, w, h, true);
  fleet(ctx, model, w, h, octoW, true);
  if (look === "drones") beams(ctx, model, w, h, octoW);
  for (const b of model.boats) {
    const k = Math.min(1, b.t / b.dur);
    const x = (b.sx + (b.ex - b.sx) * k) * w;
    const y = (b.sy + (b.ey - b.sy) * k) * h + Math.sin(time * 6) * 1.5;
    if (neuro) {
      drawNeuroBall(ctx, x, y, w * 0.004);
      continue;
    }
    if (look === "penguins") {
      // zlecenie dla innego agenta: mała rybka
      ctx.save();
      ctx.translate(x, y);
      drawFish(ctx, w * 0.022, b.ex >= b.sx ? 1 : -1, "#f7a63b", time + b.id, true, false);
      ctx.restore();
      continue;
    }
    if (look === "drones") {
      // zlecenie dla innego agenta: mały dron
      ctx.save();
      ctx.translate(x, y);
      drawDrone(ctx, w * 0.022, "#5eead4", time + b.id, true, false, "", true);
      ctx.restore();
      continue;
    }
    ctx.fillStyle = "#8b5a2b";
    ctx.beginPath();
    ctx.ellipse(x, y, w * 0.012, w * 0.005, 0, 0, Math.PI);
    ctx.fill();
    ctx.fillStyle = "#2a2018";
    ctx.beginPath();
    ctx.arc(x, y - w * 0.006, w * 0.003, 0, Math.PI * 2);
    ctx.fill();
  }
  for (const p of model.projectiles) drawProjectile(ctx, p, w, h, octoW, look);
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
