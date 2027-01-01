// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Rysunek Zatoki w stylach z postacią (`shared/worlds`): tło, zadanie, pocisk i wykonawca w oddali. Pingwiny i Egipt
 * mają własne pliki (`ice.ts`, `desert.ts`), style z danych (`shared/worlds/mascots.ts`) rysuje ten plik.
 */

import type { CritterLook } from "@/shared/look";
import { mascotFor, SHOTS, SLEIGH, TASKS, type Shape, type WorldId } from "@/shared/worlds/mascots";
import { drawDesert, drawFarCamel, drawSandball, drawScarab } from "./desert";
import { drawFarPenguin, drawFish, drawIceSea, drawSnowball } from "./ice";

export interface Paint {
  background: (ctx: CanvasRenderingContext2D, w: number, h: number, time: number, compact: boolean) => void;
  /** zadanie w (0, 0), skierowane w `dir`, długości `L`; `seed` wybiera odmianę */
  task: (ctx: CanvasRenderingContext2D, L: number, dir: 1 | -1, color: string, time: number, moving: boolean, alert: boolean, seed: number) => void;
  /** pocisk o promieniu `r`, lecący pod kątem `angle` */
  shot: (ctx: CanvasRenderingContext2D, x: number, y: number, r: number, angle: number, time: number) => void;
  far: (ctx: CanvasRenderingContext2D, x: number, y: number, r: number, color: string, count: number, time: number) => void;
  /** ślad pocisku na orbicie i linia zlecenia */
  trail: string;
  line: string;
  /** kolor małego zadania posyłanego innemu agentowi */
  errand: string;
}

/** Kształty z danych na canvasie; `color` wstawia się w miejsce `AGENT`. */
export function drawShapes(ctx: CanvasRenderingContext2D, shapes: readonly Shape[], color: string): void {
  const paint = (value: string) => (value === "AGENT" ? color : value);
  const alpha = ctx.globalAlpha;
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  for (const [d, fill, stroke, width, opacity] of shapes) {
    const path = new Path2D(d);
    ctx.globalAlpha = alpha * (opacity ?? 1);
    if (fill) {
      ctx.fillStyle = paint(fill);
      ctx.fill(path);
    }
    if (stroke && width) {
      ctx.strokeStyle = paint(stroke);
      ctx.lineWidth = width;
      ctx.stroke(path);
    }
  }
  ctx.globalAlpha = alpha;
}

type Stop = readonly [number, string];

function gradient(ctx: CanvasRenderingContext2D, from: number, to: number, stops: readonly Stop[]): CanvasGradient {
  const g = ctx.createLinearGradient(0, from, 0, to);
  for (const [at, color] of stops) g.addColorStop(at, color);
  return g;
}

/** Niebo do horyzontu i ziemia pod nim; zwraca wysokość horyzontu. */
function ground(ctx: CanvasRenderingContext2D, w: number, h: number, compact: boolean, sky: readonly Stop[], land: readonly Stop[]): number {
  const line = compact ? h * 0.2 : h * 0.24;
  ctx.fillStyle = gradient(ctx, 0, line, sky);
  ctx.fillRect(0, 0, w, line);
  ctx.fillStyle = gradient(ctx, line, h, land);
  ctx.fillRect(0, line, w, h - line);
  return line;
}

/** Stałe „losowe” miejsce numer `i`, w ułamkach. */
const spot = (i: number) => [((i * 61) % 100) / 100, ((i * 29) % 100) / 100] as const;

function dot(ctx: CanvasRenderingContext2D, x: number, y: number, r: number): void {
  ctx.beginPath();
  ctx.arc(x, y, r, 0, Math.PI * 2);
  ctx.fill();
}

function polygon(ctx: CanvasRenderingContext2D, color: string, points: readonly (readonly [number, number])[]): void {
  ctx.fillStyle = color;
  ctx.beginPath();
  points.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)));
  ctx.closePath();
  ctx.fill();
}

/** Iskry, świetliki albo pył unoszące się nad ziemią. */
function motes(ctx: CanvasRenderingContext2D, w: number, h: number, line: number, time: number, color: string, speed: number): void {
  ctx.fillStyle = color;
  for (let i = 0; i < 34; i += 1) {
    const [a, b] = spot(i);
    const span = h - line;
    const y = line + ((((b * span - time * (speed + (i % 5) * 3)) % span) + span) % span);
    dot(ctx, a * w + Math.sin(time * 1.4 + i) * 6, y, 1 + (i % 3) * 0.5);
  }
}

function drawVolcanoGround(ctx: CanvasRenderingContext2D, w: number, h: number, time: number, compact: boolean): void {
  const line = ground(ctx, w, h, compact, [[0, "#221327"], [1, "#a8431f"]], [[0, "#4a2a26"], [1, "#1c1013"]]);
  for (const [at, height, half] of [[0.14, 0.9, 0.13], [0.8, 0.6, 0.1]] as const) {
    const x = at * w;
    const top = line - line * height;
    polygon(ctx, "#2f1c22", [[x - w * half, line], [x - w * half * 0.18, top], [x + w * half * 0.18, top], [x + w * half, line]]);
    ctx.strokeStyle = "#ff7a1f";
    ctx.lineWidth = Math.max(2, w * 0.004);
    ctx.beginPath();
    ctx.moveTo(x - w * half * 0.08, top);
    ctx.quadraticCurveTo(x - w * half * 0.3, (top + line) / 2, x - w * half * 0.45, line);
    ctx.moveTo(x + w * half * 0.1, top);
    ctx.quadraticCurveTo(x + w * half * 0.14, (top + line) / 2, x + w * half * 0.4, line);
    ctx.stroke();
    ctx.fillStyle = "rgba(90,66,78,0.6)";
    for (let i = 0; i < 4; i += 1) {
      const t = (time * 0.12 + i / 4) % 1;
      dot(ctx, x + Math.sin(t * 6 + i) * w * 0.012, top - t * line * 0.5, w * 0.008 * (1 + t * 2));
    }
  }
  // rzeka lawy
  ctx.fillStyle = "#ff6a1f";
  ctx.beginPath();
  ctx.moveTo(0, line + h * 0.012);
  for (let x = 0; x <= w; x += 32) ctx.lineTo(x, line + h * 0.012 + Math.sin(x / (w * 0.12) + time) * h * 0.005);
  for (let x = w; x >= 0; x -= 32) ctx.lineTo(x, line + h * 0.045 + Math.sin(x / (w * 0.16) + 2 + time * 0.6) * h * 0.007);
  ctx.closePath();
  ctx.fill();
  // spękana skała
  ctx.strokeStyle = `rgba(255,122,31,${0.25 + Math.sin(time * 1.5) * 0.08})`;
  ctx.lineWidth = 1.6;
  for (let i = 0; i < 16; i += 1) {
    const [a, b] = spot(i + 3);
    const x = a * w;
    const y = line + h * 0.09 + b * (h - line - h * 0.12);
    ctx.beginPath();
    ctx.moveTo(x - 18, y);
    ctx.lineTo(x - 4, y + 5);
    ctx.lineTo(x + 8, y - 2);
    ctx.lineTo(x + 22, y + 3);
    ctx.stroke();
  }
  motes(ctx, w, h, line, time, "rgba(255,170,70,0.75)", 14);
}

function drawSpaceGround(ctx: CanvasRenderingContext2D, w: number, h: number, time: number, compact: boolean): void {
  const line = ground(ctx, w, h, compact, [[0, "#070a1c"], [1, "#1c1a48"]], [[0, "#1c1a48"], [0.5, "#121436"], [1, "#080a1e"]]);
  ctx.fillStyle = "#fff";
  for (let i = 0; i < 90; i += 1) {
    const [a, b] = spot(i);
    ctx.globalAlpha = 0.35 + Math.abs(Math.sin(time * 0.7 + i)) * 0.5;
    dot(ctx, ((a + i * 0.0137) % 1) * w, ((b + i * 0.0071) % 1) * h, 0.5 + (i % 3) * 0.45);
  }
  ctx.globalAlpha = 1;
  const planet = line * 0.3;
  ctx.fillStyle = "#d9a066";
  dot(ctx, w * 0.6, line * 0.45, planet);
  ctx.strokeStyle = "rgba(233,211,168,0.75)";
  ctx.lineWidth = Math.max(1.5, planet * 0.12);
  ctx.beginPath();
  ctx.ellipse(w * 0.6, line * 0.47, planet * 1.75, planet * 0.36, -0.28, 0, Math.PI * 2);
  ctx.stroke();
  ctx.fillStyle = "#6fa8d8";
  dot(ctx, w * 0.12, line * 0.36, line * 0.11);
  ctx.fillStyle = "rgba(120,80,180,0.12)";
  ctx.beginPath();
  ctx.ellipse(w * 0.3, h * 0.55, w * 0.28, h * 0.14, -0.2, 0, Math.PI * 2);
  ctx.ellipse(w * 0.78, h * 0.72, w * 0.2, h * 0.11, 0.2, 0, Math.PI * 2);
  ctx.fill();
  // spadająca gwiazda
  const t = (time * 0.14) % 1;
  if (t < 0.25) {
    ctx.strokeStyle = `rgba(255,255,255,${0.8 - t * 3})`;
    ctx.lineWidth = 1.4;
    ctx.beginPath();
    ctx.moveTo(w * (0.9 - t), h * (0.08 + t * 0.6));
    ctx.lineTo(w * (0.9 - t) + 40, h * (0.08 + t * 0.6) - 18);
    ctx.stroke();
  }
}

function drawDungeonGround(ctx: CanvasRenderingContext2D, w: number, h: number, time: number, compact: boolean): void {
  const line = ground(ctx, w, h, compact, [[0, "#15121c"], [1, "#3d2b30"]], [[0, "#3a2d37"], [1, "#171219"]]);
  // stalaktyty
  for (let i = 0; i < 18; i += 1) {
    const x = ((i + spot(i)[0] * 0.6) / 18) * w;
    polygon(ctx, "#221c2a", [[x - w * 0.022, 0], [x + w * 0.022, 0], [x, line * (0.2 + spot(i + 5)[1] * 0.5)]]);
  }
  // kolumny z pochodniami na horyzoncie
  for (const at of [0.08, 0.34, 0.66, 0.92]) {
    const x = at * w;
    ctx.fillStyle = "#4a3d48";
    ctx.fillRect(x - w * 0.01, line * 0.28, w * 0.02, line * 0.72);
    ctx.fillStyle = "rgba(255,154,42,0.16)";
    dot(ctx, x, line * 0.5, line * (0.24 + Math.sin(time * 7 + at * 30) * 0.02));
    ctx.fillStyle = "#ff9a2a";
    dot(ctx, x, line * 0.5, line * 0.06);
  }
  // płyty posadzki
  ctx.strokeStyle = "rgba(160,135,150,0.14)";
  ctx.lineWidth = 2;
  for (let i = 1; i <= 7; i += 1) {
    const y = line + (h - line) * (i / 7.5) ** 1.3;
    ctx.beginPath();
    ctx.moveTo(0, y);
    ctx.lineTo(w, y);
    for (let x = ((i % 2) * w) / 16; x < w; x += w / 8) {
      ctx.moveTo(x, y);
      ctx.lineTo(x, y + (h - line) * 0.08);
    }
    ctx.stroke();
  }
  ctx.strokeStyle = `rgba(255,110,31,${0.45 + Math.sin(time * 1.8) * 0.15})`;
  ctx.lineWidth = 2.4;
  for (let i = 0; i < 6; i += 1) {
    const [a, b] = spot(i * 3 + 2);
    const x = a * w;
    const y = line + h * 0.1 + b * (h - line - h * 0.14);
    ctx.beginPath();
    ctx.moveTo(x - 30, y);
    ctx.lineTo(x - 6, y + 8);
    ctx.lineTo(x + 10, y - 3);
    ctx.lineTo(x + 34, y + 6);
    ctx.stroke();
  }
  motes(ctx, w, h, line, time, "rgba(255,138,42,0.6)", 10);
}

function drawForestGround(ctx: CanvasRenderingContext2D, w: number, h: number, time: number, compact: boolean): void {
  const line = ground(ctx, w, h, compact, [[0, "#14324a"], [1, "#6f9f7c"]], [[0, "#3f7548"], [1, "#16301f"]]);
  ctx.fillStyle = "#f6f2cf";
  dot(ctx, w * 0.56, line * 0.3, line * 0.11);
  for (let i = 0; i < 26; i += 1) {
    const x = ((i + spot(i)[0]) / 26) * w;
    const height = line * (0.35 + spot(i + 7)[1] * 0.45);
    polygon(ctx, i % 2 ? "#1e4a3c" : "#26594a", [[x - w * 0.028, line], [x, line - height], [x + w * 0.028, line]]);
  }
  // trawa i grzyby na polanie
  ctx.strokeStyle = "rgba(150,205,120,0.3)";
  ctx.lineWidth = 1.6;
  for (let i = 0; i < 28; i += 1) {
    const [a, b] = spot(i + 1);
    const x = a * w;
    const y = line + h * 0.06 + b * (h - line - h * 0.08);
    const sway = Math.sin(time * 1.2 + i) * 2;
    ctx.beginPath();
    ctx.moveTo(x - 6, y - 7);
    ctx.quadraticCurveTo(x - 2, y, x, y);
    ctx.quadraticCurveTo(x + sway * 0.3, y - 8, x + sway, y - 11);
    ctx.moveTo(x, y);
    ctx.quadraticCurveTo(x + 3, y - 3, x + 7, y - 6);
    ctx.stroke();
  }
  motes(ctx, w, h, line, time, "rgba(232,255,154,0.7)", 5);
}

/** Salon: ściana w pasy z oknem i norką, na dole deski i dywan. */
function drawRoomGround(ctx: CanvasRenderingContext2D, w: number, h: number, time: number, compact: boolean): void {
  const line = ground(ctx, w, h, compact, [[0, "#3a2436"], [1, "#7a4a48"]], [[0, "#8a5a34"], [1, "#4a2c1a"]]);
  ctx.fillStyle = "rgba(255,255,255,0.04)";
  for (let x = 0; x < w; x += 44) ctx.fillRect(x, 0, 16, line);
  // okno z księżycem i zasłonami
  const [wx, ww, wh] = [w * 0.54, Math.max(60, w * 0.09), line * 0.62];
  ctx.fillStyle = "#1d2a55";
  ctx.fillRect(wx, line * 0.16, ww, wh);
  ctx.fillStyle = "#f6f2cf";
  dot(ctx, wx + ww * 0.68, line * 0.34, ww * 0.1);
  ctx.fillStyle = "#b5473a";
  ctx.fillRect(wx - ww * 0.14, line * 0.12, ww * 0.18, wh * 1.12);
  ctx.fillRect(wx + ww * 0.96, line * 0.12, ww * 0.18, wh * 1.12);
  // lampy i norki
  for (const at of [0.1, 0.88]) {
    const x = at * w;
    ctx.fillStyle = "rgba(255,217,138,0.18)";
    dot(ctx, x, line * 0.48, line * (0.34 + Math.sin(time * 1.3 + at * 9) * 0.02));
    ctx.fillStyle = "#4a3528";
    ctx.fillRect(x - 2, line * 0.5, 4, line * 0.5);
    polygon(ctx, "#f3d9a0", [[x - line * 0.1, line * 0.38], [x + line * 0.1, line * 0.38], [x + line * 0.17, line * 0.56], [x - line * 0.17, line * 0.56]]);
  }
  ctx.fillStyle = "#1c1014";
  for (const at of [0.3, 0.74]) {
    ctx.beginPath();
    ctx.ellipse(at * w, line, line * 0.1, line * 0.16, 0, Math.PI, Math.PI * 2);
    ctx.fill();
  }
  ctx.fillStyle = "#8a5c44";
  ctx.fillRect(0, line - 3, w, 5);
  // deski
  ctx.strokeStyle = "rgba(60,34,18,0.55)";
  ctx.lineWidth = 2;
  for (let i = 1; i <= 7; i += 1) {
    const y = line + (h - line) * (i / 7.5) ** 1.3;
    ctx.beginPath();
    ctx.moveTo(0, y);
    ctx.lineTo(w, y);
    for (let x = ((i % 3) * w) / 15; x < w; x += w / 5) {
      ctx.moveTo(x, y);
      ctx.lineTo(x, y + (h - line) * 0.07);
    }
    ctx.stroke();
  }
  // dywan
  ctx.fillStyle = "rgba(181,71,58,0.5)";
  ctx.beginPath();
  ctx.ellipse(w * 0.5, line + (h - line) * 0.55, w * 0.3, (h - line) * 0.28, 0, 0, Math.PI * 2);
  ctx.fill();
  ctx.strokeStyle = "rgba(243,217,160,0.4)";
  ctx.setLineDash([14, 10]);
  ctx.beginPath();
  ctx.ellipse(w * 0.5, line + (h - line) * 0.55, w * 0.25, (h - line) * 0.21, 0, 0, Math.PI * 2);
  ctx.stroke();
  ctx.setLineDash([]);
  motes(ctx, w, h, line, time, "rgba(255,217,138,0.35)", 3);
}

/** Podwórko: niebo, płot i trawnik z kwiatami. */
function drawYardGround(ctx: CanvasRenderingContext2D, w: number, h: number, time: number, compact: boolean): void {
  const line = ground(ctx, w, h, compact, [[0, "#8fd0f4"], [1, "#e4f5fd"]], [[0, "#7fba58"], [1, "#4c8434"]]);
  ctx.fillStyle = "#ffdd55";
  dot(ctx, w * 0.56, line * 0.3, line * 0.13);
  ctx.fillStyle = "rgba(255,255,255,0.9)";
  for (const [at, height, size] of [[0.16, 0.34, 1], [0.44, 0.2, 0.7], [0.82, 0.4, 0.85]] as const) {
    const x = ((at * w + time * 4) % (w * 1.1)) - w * 0.05;
    const r = line * 0.1 * size;
    dot(ctx, x, line * height, r);
    dot(ctx, x + r * 1.2, line * height - r * 0.4, r * 1.25);
    dot(ctx, x + r * 2.5, line * height, r * 0.9);
  }
  // płot
  ctx.fillStyle = "#fbf6ea";
  const step = Math.max(16, w / 44);
  for (let x = 0; x < w; x += step) polygon(ctx, "#fbf6ea", [[x, line], [x, line * 0.68], [x + step * 0.28, line * 0.6], [x + step * 0.56, line * 0.68], [x + step * 0.56, line]]);
  ctx.fillRect(0, line * 0.76, w, line * 0.05);
  // trawa i kwiaty
  ctx.strokeStyle = "rgba(40,100,30,0.35)";
  ctx.lineWidth = 1.6;
  for (let i = 0; i < 30; i += 1) {
    const [a, b] = spot(i + 1);
    const x = a * w;
    const y = line + h * 0.06 + b * (h - line - h * 0.08);
    const sway = Math.sin(time * 1.4 + i) * 2;
    ctx.beginPath();
    ctx.moveTo(x - 5, y - 7);
    ctx.lineTo(x, y);
    ctx.lineTo(x + sway, y - 10);
    ctx.moveTo(x, y);
    ctx.lineTo(x + 6, y - 6);
    ctx.stroke();
  }
  for (let i = 0; i < 12; i += 1) {
    const [a, b] = spot(i * 5 + 3);
    ctx.fillStyle = ["#fff", "#ffd34d", "#f29ac0"][i % 3] ?? "#fff";
    dot(ctx, a * w, line + h * 0.08 + b * (h - line - h * 0.1), 3);
  }
}

/** Święta: nocne niebo z saniami, las choinek z lampkami, śnieg na ziemi i w powietrzu. */
function drawChristmasGround(ctx: CanvasRenderingContext2D, w: number, h: number, time: number, compact: boolean): void {
  const line = ground(ctx, w, h, compact, [[0, "#0b1538"], [1, "#33467f"]], [[0, "#8d9fcf"], [0.5, "#5f73a8"], [1, "#384878"]]);
  ctx.fillStyle = "#f7f2d4";
  dot(ctx, w * 0.6, line * 0.4, line * 0.2);
  // sanie z reniferami od lewej do prawej
  ctx.save();
  ctx.translate(((time * 0.045) % 1.4) * w - w * 0.2, line * 0.46 + Math.sin(time * 1.2) * line * 0.04);
  ctx.scale(line / 340, line / 340);
  drawShapes(ctx, SLEIGH, "#f0c04a");
  ctx.restore();
  const lights = ["#ffd45c", "#ff5a5a", "#6fd0ff"];
  for (let i = 0; i < 20; i += 1) {
    const x = ((i + spot(i)[0]) / 20) * w;
    const height = line * (0.3 + spot(i + 7)[1] * 0.35);
    polygon(ctx, i % 2 ? "#17503a" : "#1f6b45", [[x - w * 0.024, line], [x, line - height], [x + w * 0.024, line]]);
    ctx.fillStyle = lights[i % lights.length] ?? "#fff";
    ctx.globalAlpha = 0.55 + Math.abs(Math.sin(time * 1.6 + i)) * 0.45;
    dot(ctx, x - w * 0.006, line - height * 0.28, 2.2);
    dot(ctx, x + w * 0.004, line - height * 0.55, 2);
    ctx.globalAlpha = 1;
  }
  // zaspy
  ctx.fillStyle = "rgba(244,247,255,0.2)";
  for (let i = 0; i < 9; i += 1) {
    const [a, b] = spot(i + 2);
    ctx.beginPath();
    ctx.ellipse(a * w, line + h * 0.1 + b * (h - line - h * 0.12), w * 0.05, h * 0.018, 0, 0, Math.PI * 2);
    ctx.fill();
  }
  // padający śnieg
  ctx.fillStyle = "rgba(255,255,255,0.85)";
  for (let i = 0; i < 60; i += 1) {
    const [a, b] = spot(i);
    const y = (b * h + time * (16 + (i % 5) * 5)) % h;
    dot(ctx, ((a + i * 0.0137) % 1) * w + Math.sin(time + i) * 8, y, 1 + (i % 3) * 0.7);
  }
}

const seedPick = <T>(list: readonly T[], seed: number): T => list[Math.abs(Math.round(seed)) % list.length] as T;

/** Zadanie z danych: meteoryt leci z ogonem, asteroida się obraca, UFO, potwory, myszy i kości się kołyszą. */
function worldTask(world: WorldId): Paint["task"] {
  return (ctx, L, dir, color, time, moving, alert, seed) => {
    const variant = TASKS[world].length > 1 ? Math.abs(Math.round(seed)) % TASKS[world].length : 0;
    ctx.save();
    ctx.translate(0, -L * 0.28 + Math.sin(time * (moving ? 5 : 2)) * L * 0.03);
    ctx.scale(dir * (L / 42), L / 42);
    if (alert) ctx.scale(1.14, 1.14);
    if (world === "space" && variant === 0) ctx.rotate(time * 0.7);
    else if (world !== "volcano") ctx.rotate(Math.sin(time * 3) * 0.08);
    drawShapes(ctx, seedPick(TASKS[world], variant), color);
    ctx.restore();
  };
}

function worldShot(world: WorldId): Paint["shot"] {
  return (ctx, x, y, r, angle, time) => {
    ctx.save();
    ctx.translate(x, y);
    ctx.rotate(world === "dungeon" || world === "cats" || world === "dogs" ? time * 14 : angle);
    ctx.scale(r / 8, r / 8);
    drawShapes(ctx, SHOTS[world], "#e0b04a");
    ctx.restore();
  };
}

/** Wykonawca w oddali: ta sama postać w miniaturze na skrawku ziemi, wokół niego zadania. */
function worldFar(world: WorldId, ledge: string, task: Paint["task"]): Paint["far"] {
  return (ctx, x, y, r, color, count, time) => {
    const m = mascotFor(world, color);
    ctx.fillStyle = ledge;
    ctx.beginPath();
    ctx.ellipse(x, y + r * 1.5, r * 1.7, r * 0.35, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.save();
    ctx.translate(x, y);
    ctx.scale(r / 62, r / 62);
    ctx.translate(-80, -80);
    for (const part of [m.back, m.body, m.armL, m.armR, m.head]) drawShapes(ctx, part, color);
    ctx.fillStyle = "#fff";
    dot(ctx, 67, 56, 7.5);
    dot(ctx, 93, 56, 7.5);
    ctx.fillStyle = "#10131c";
    dot(ctx, 67, 57, 4.2);
    dot(ctx, 93, 57, 4.2);
    drawShapes(ctx, m.front, color);
    ctx.restore();
    const n = Math.min(7, count);
    for (let i = 0; i < n; i += 1) {
      const a = (i / n) * Math.PI * 2 + 0.6;
      ctx.save();
      ctx.translate(x + Math.cos(a) * r * 2.8 + Math.sin(time * 0.6 + i), y + r * 1.8 + Math.abs(Math.sin(a)) * r * 1.2);
      task(ctx, r * 1.2, Math.cos(a) > 0 ? -1 : 1, color, time + i, true, false, i);
      ctx.restore();
    }
  };
}

function world(id: WorldId, background: Paint["background"], ledge: string, trail: string, line: string, errand: string): Paint {
  const task = worldTask(id);
  return { background, task, shot: worldShot(id), far: worldFar(id, ledge, task), trail, line, errand };
}

export const PAINTS: Record<CritterLook, Paint> = {
  penguins: { background: drawIceSea, task: drawFish, shot: (ctx, x, y, r) => drawSnowball(ctx, x, y, r), far: drawFarPenguin, trail: "#eef6ff", line: "#dff1ff", errand: "#f7a63b" },
  egypt: { background: drawDesert, task: drawScarab, shot: (ctx, x, y, r) => drawSandball(ctx, x, y, r), far: drawFarCamel, trail: "#f2d493", line: "#f0cd72", errand: "#3fa58a" },
  volcano: world("volcano", drawVolcanoGround, "#4a2f30", "#ff9a3a", "#ffb13d", "#e0553a"),
  space: world("space", drawSpaceGround, "#646a80", "#8ff6ff", "#4ff0ff", "#4ab8c4"),
  dungeon: world("dungeon", drawDungeonGround, "#6b5c66", "#ffd27a", "#ffc53d", "#e0b04a"),
  elves: world("elves", drawForestGround, "#a8743c", "#f2f7c0", "#e8ff9a", "#d9433a"),
  cats: world("cats", drawRoomGround, "#b5473a", "#ffd0e0", "#ffb3d1", "#d9538a"),
  dogs: world("dogs", drawYardGround, "#8a6038", "#fffbd0", "#8a5a30", "#c98a4a"),
  christmas: world("christmas", drawChristmasGround, "#f4f7ff", "#ffffff", "#ffd45c", "#e0553a"),
};
