// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Realistyczne morze na canvasie, wspólne dla ekranu logowania, Zatoki i sceny w czacie: niebo ze słońcem i chmurami,
 * powierzchnia morza w perspektywie z odblaskami, widok pod wodą (promienie światła, zawiesina, dno), statki
 * (kontenerowiec, jacht, kuter, szkuner) i ryby. Bez zewnętrznych obrazów i bez stanu: położenie wynika z czasu,
 * więc kolejne klatki można rysować w dowolnym rytmie (karta ukryta, ograniczony ruch).
 */

export interface OceanPalette {
  skyTop: string;
  skyMid: string;
  skyHorizon: string;
  /** położenie słońca w ułamkach szerokości i wysokości nieba */
  sunX: number;
  sunY: number;
  sunCore: string;
  sunGlow: string;
  cloud: string;
  surfaceFar: string;
  surfaceNear: string;
  glint: string;
  deepTop: string;
  deepMid: string;
  deepBottom: string;
  ray: string;
  fishBack: string;
  fishBelly: string;
  haze: string;
}

/** Pogodny dzień. */
export const DAY: OceanPalette = {
  skyTop: "#4f86bd",
  skyMid: "#8fb9db",
  skyHorizon: "#dde8ee",
  sunX: 0.78,
  sunY: 0.28,
  sunCore: "#fffdf4",
  sunGlow: "#fff3d6",
  cloud: "#ffffff",
  surfaceFar: "#6d97ad",
  surfaceNear: "#123d58",
  glint: "#fffbea",
  deepTop: "#2b7d99",
  deepMid: "#0e4864",
  deepBottom: "#03192a",
  ray: "#d9f4ff",
  fishBack: "#22394a",
  fishBelly: "#c3d1d8",
  haze: "#c9d9e2",
};

/** Zmierzch (strona logowania domenowego). */
export const DUSK: OceanPalette = {
  skyTop: "#27365f",
  skyMid: "#8a6f8f",
  skyHorizon: "#f1bf8a",
  sunX: 0.24,
  sunY: 0.82,
  sunCore: "#fff1cf",
  sunGlow: "#ffb067",
  cloud: "#f4c6a7",
  surfaceFar: "#a77f78",
  surfaceNear: "#14263c",
  glint: "#ffd9a0",
  deepTop: "#285c72",
  deepMid: "#0b3046",
  deepBottom: "#020f1b",
  ray: "#ffe2bf",
  fishBack: "#1c2c3a",
  fishBelly: "#a9b4bb",
  haze: "#d9b59e",
};

function hex(c: string): [number, number, number] {
  const n = parseInt(c.slice(1), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

function mixHex(a: string, b: string, k: number): string {
  const x = hex(a);
  const y = hex(b);
  const out = x.map((v, i) => Math.round(v + ((y[i] ?? v) - v) * k));
  return `#${out.map((v) => v.toString(16).padStart(2, "0")).join("")}`;
}

/** Kolor z przezroczystością: `rgba` z koloru `#rrggbb`. */
export function rgba(c: string, a: number): string {
  const [r, g, b] = hex(c);
  return `rgba(${r},${g},${b},${a})`;
}

/** Płynne przejście między porami dnia (``k`` od 0 do 1). */
export function mixPalette(a: OceanPalette, b: OceanPalette, k: number): OceanPalette {
  if (k <= 0) return a;
  if (k >= 1) return b;
  const out = { ...a };
  for (const key of Object.keys(a) as (keyof OceanPalette)[]) {
    const va = a[key];
    const vb = b[key];
    (out as Record<string, string | number>)[key] = typeof va === "number" && typeof vb === "number" ? va + (vb - va) * k : mixHex(va as string, vb as string, k);
  }
  return out;
}

/** Deterministyczny „los” z liczby (te same ryby i chmury w każdej klatce). */
export function seeded(n: number): number {
  const x = Math.sin(n * 127.1 + 311.7) * 43758.5453;
  return x - Math.floor(x);
}

// ---------------------------------------------------------------------------------------------------------------- niebo

export function drawSky(ctx: CanvasRenderingContext2D, w: number, horizon: number, p: OceanPalette, time: number): void {
  const sky = ctx.createLinearGradient(0, 0, 0, horizon);
  sky.addColorStop(0, p.skyTop);
  sky.addColorStop(0.55, p.skyMid);
  sky.addColorStop(1, p.skyHorizon);
  ctx.fillStyle = sky;
  ctx.fillRect(0, 0, w, horizon + 1);
  // słońce: szeroka poświata i jasna tarcza
  const sx = p.sunX * w;
  const sy = p.sunY * horizon;
  const big = Math.max(w, horizon) * 0.55;
  const glow = ctx.createRadialGradient(sx, sy, 0, sx, sy, big);
  glow.addColorStop(0, rgba(p.sunGlow, 0.75));
  glow.addColorStop(0.18, rgba(p.sunGlow, 0.3));
  glow.addColorStop(1, rgba(p.sunGlow, 0));
  ctx.fillStyle = glow;
  ctx.fillRect(0, 0, w, horizon + 1);
  const core = Math.max(10, Math.min(w, 1600) * 0.016);
  const disc = ctx.createRadialGradient(sx, sy, 0, sx, sy, core * 2.4);
  disc.addColorStop(0, rgba(p.sunCore, 1));
  disc.addColorStop(0.42, rgba(p.sunCore, 0.95));
  disc.addColorStop(1, rgba(p.sunCore, 0));
  ctx.fillStyle = disc;
  ctx.beginPath();
  ctx.arc(sx, sy, core * 2.4, 0, Math.PI * 2);
  ctx.fill();
  // chmury: miękkie, rozciągnięte kłęby wolno płynące w prawo
  for (let i = 0; i < 7; i += 1) {
    const span = w + 600;
    const cx = ((seeded(i) * span + time * (3 + seeded(i + 9) * 4)) % span) - 300;
    const cy = horizon * (0.16 + seeded(i + 3) * 0.5);
    const cw = 120 + seeded(i + 5) * 260;
    const ch = cw * (0.12 + seeded(i + 7) * 0.08);
    const alpha = 0.18 + seeded(i + 11) * 0.22;
    for (let j = 0; j < 5; j += 1) {
      const ox = (j - 2) * cw * 0.2 + seeded(i * 10 + j) * cw * 0.1;
      const oy = -Math.abs(2 - j) * -ch * 0.15 - seeded(i * 7 + j) * ch * 0.4;
      const r = cw * (0.22 + seeded(i * 3 + j) * 0.12);
      const g = ctx.createRadialGradient(cx + ox, cy + oy, 0, cx + ox, cy + oy, r);
      g.addColorStop(0, rgba(p.cloud, alpha));
      g.addColorStop(1, rgba(p.cloud, 0));
      ctx.fillStyle = g;
      ctx.beginPath();
      ctx.ellipse(cx + ox, cy + oy, r, r * 0.45, 0, 0, Math.PI * 2);
      ctx.fill();
    }
  }
  // mgiełka przy horyzoncie
  const haze = ctx.createLinearGradient(0, horizon - horizon * 0.18, 0, horizon);
  haze.addColorStop(0, rgba(p.haze, 0));
  haze.addColorStop(1, rgba(p.haze, 0.55));
  ctx.fillStyle = haze;
  ctx.fillRect(0, horizon - horizon * 0.18, w, horizon * 0.18 + 1);
}

// --------------------------------------------------------------------------------------- powierzchnia (widok z góry)

/** Morze od horyzontu do dołu: kolor głębi, rozkołys, drobne grzbiety fal i ścieżka odblasku słońca. */
export function drawOpenSea(ctx: CanvasRenderingContext2D, w: number, h: number, horizon: number, p: OceanPalette, time: number, detail = 1): void {
  const water = ctx.createLinearGradient(0, horizon, 0, h);
  water.addColorStop(0, p.surfaceFar);
  water.addColorStop(0.35, mixHex(p.surfaceFar, p.surfaceNear, 0.55));
  water.addColorStop(1, p.surfaceNear);
  ctx.fillStyle = water;
  ctx.fillRect(0, horizon, w, h - horizon);
  // długa fala: szerokie, ciemniejsze i jaśniejsze pasy
  for (let i = 0; i < 6; i += 1) {
    const k = (i + ((time * 0.04) % 1)) / 6;
    const y = horizon + k ** 1.8 * (h - horizon);
    const band = 6 + k * 40;
    const g = ctx.createLinearGradient(0, y - band, 0, y + band);
    g.addColorStop(0, "rgba(255,255,255,0)");
    g.addColorStop(0.5, `rgba(255,255,255,${0.025 + k * 0.03})`);
    g.addColorStop(1, "rgba(0,20,40,0)");
    ctx.fillStyle = g;
    ctx.fillRect(0, y - band, w, band * 2);
  }
  // grzbiety fal: krótkie łuki, mniejsze i gęstsze ku horyzontowi
  const rows = Math.round(26 * detail);
  for (let r = 0; r < rows; r += 1) {
    const k = (r + 1) / rows;
    const y = horizon + k ** 1.7 * (h - horizon);
    const len = 4 + k * 26;
    const step = 10 + k * 46;
    const a = 0.08 + k * 0.12;
    ctx.lineWidth = 0.6 + k * 1.4;
    for (let x = -step + ((r * 37) % step); x < w + step; x += step) {
      const n = seeded(r * 131 + Math.floor(x));
      const phase = time * (0.7 + n) + n * 6.28;
      const life = (Math.sin(phase) + 1) / 2;
      if (life < 0.35) continue;
      const xx = x + n * step * 0.6 + Math.sin(time * 0.3 + r) * 4;
      const yy = y + (n - 0.5) * step * 0.18;
      ctx.strokeStyle = `rgba(235,246,252,${a * life})`;
      ctx.beginPath();
      ctx.moveTo(xx - len / 2, yy + len * 0.05);
      ctx.quadraticCurveTo(xx, yy - len * 0.12, xx + len / 2, yy + len * 0.05);
      ctx.stroke();
      ctx.strokeStyle = `rgba(0,18,36,${a * 0.6 * life})`;
      ctx.beginPath();
      ctx.moveTo(xx - len / 2, yy + len * 0.14);
      ctx.quadraticCurveTo(xx, yy + len * 0.02, xx + len / 2, yy + len * 0.14);
      ctx.stroke();
    }
  }
  // ścieżka odblasku słońca: iskry pod słońcem, szersze bliżej
  const sx = p.sunX * w;
  const sparks = Math.round(160 * detail);
  for (let i = 0; i < sparks; i += 1) {
    const k = seeded(i * 3 + 1) ** 1.3;
    const y = horizon + 2 + k * (h - horizon);
    const spread = 18 + k * w * 0.22;
    const x = sx + (seeded(i * 3 + 2) - 0.5) * 2 * spread;
    const twinkle = Math.sin(time * (2 + seeded(i) * 4) + i) * 0.5 + 0.5;
    if (twinkle < 0.55) continue;
    const near = 1 - Math.abs(x - sx) / spread;
    ctx.fillStyle = rgba(p.glint, (0.25 + 0.55 * twinkle) * near * (1 - k * 0.5));
    ctx.fillRect(x, y, 1.5 + k * 7, 0.8 + k * 1.6);
  }
  // mgiełka tuż pod horyzontem
  const haze = ctx.createLinearGradient(0, horizon, 0, horizon + (h - horizon) * 0.12);
  haze.addColorStop(0, rgba(p.haze, 0.5));
  haze.addColorStop(1, rgba(p.haze, 0));
  ctx.fillStyle = haze;
  ctx.fillRect(0, horizon, w, (h - horizon) * 0.12);
}

// ------------------------------------------------------------------------------------------------------- pod wodą

/** Linia wody w widoku „pół na pół”: falująca, zwraca ścieżkę do przycinania. */
export function waterlinePath(w: number, y: number, time: number, below: boolean, h: number): Path2D {
  const path = new Path2D();
  path.moveTo(0, below ? h : 0);
  for (let x = 0; x <= w + 8; x += 8) {
    path.lineTo(x, waterlineY(x, y, time));
  }
  path.lineTo(w, below ? h : 0);
  path.closePath();
  return path;
}

export function waterlineY(x: number, y: number, time: number): number {
  return y + Math.sin(x * 0.011 + time * 1.1) * 3.2 + Math.sin(x * 0.029 - time * 1.7) * 1.6 + Math.sin(x * 0.0043 + time * 0.4) * 4;
}

/** Toń pod powierzchnią: kolor głębi, promienie światła, refleksy tuż pod lustrem wody i ciemne dno. */
export function drawUnderwater(ctx: CanvasRenderingContext2D, w: number, top: number, h: number, p: OceanPalette, time: number, rise = 0): void {
  const deep = ctx.createLinearGradient(0, top - 10, 0, h);
  deep.addColorStop(0, p.deepTop);
  deep.addColorStop(0.45, p.deepMid);
  deep.addColorStop(1, p.deepBottom);
  ctx.fillStyle = deep;
  ctx.fillRect(0, top - 10, w, h - top + 10);
  // jaśniej pod słońcem
  const sx = p.sunX * w;
  const lit = ctx.createRadialGradient(sx, top, 0, sx, top, Math.max(w, h) * 0.7);
  lit.addColorStop(0, rgba(p.ray, 0.22));
  lit.addColorStop(1, rgba(p.ray, 0));
  ctx.fillStyle = lit;
  ctx.fillRect(0, top - 10, w, h - top + 10);
  // promienie: wąskie snopy rozchodzące się w dół, wolno się kołyszą
  const depth = h - top;
  for (let i = 0; i < 11; i += 1) {
    const base = sx + (seeded(i + 40) - 0.5) * w * 1.1;
    const sway = Math.sin(time * (0.12 + seeded(i) * 0.1) + i * 1.7) * 40;
    const width = 20 + seeded(i + 20) * 70;
    const lean = (base - sx) * 0.35 + sway;
    const a = (0.06 + seeded(i + 60) * 0.09) * (0.65 + 0.35 * Math.sin(time * 0.5 + i * 2.1));
    const g = ctx.createLinearGradient(0, top, 0, top + depth * 0.85);
    g.addColorStop(0, rgba(p.ray, a));
    g.addColorStop(1, rgba(p.ray, 0));
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.moveTo(base - width / 2, top);
    ctx.lineTo(base + width / 2, top);
    ctx.lineTo(base + lean + width * 1.6, top + depth * 0.85);
    ctx.lineTo(base + lean - width * 1.6, top + depth * 0.85);
    ctx.closePath();
    ctx.fill();
  }
  // kaustyki: siateczka jasnych, falujących linii tuż pod powierzchnią
  ctx.lineWidth = 1.2;
  for (let r = 0; r < 5; r += 1) {
    const y = top + 6 + r * 9;
    ctx.strokeStyle = rgba(p.ray, 0.16 - r * 0.028);
    ctx.beginPath();
    for (let x = 0; x <= w; x += 12) {
      const yy = y + Math.sin(x * 0.045 + time * (1.3 + r * 0.2) + r) * 2.6 + Math.sin(x * 0.013 - time * 0.7) * 2;
      if (x === 0) ctx.moveTo(x, yy);
      else ctx.lineTo(x, yy);
    }
    ctx.stroke();
  }
  // dno: dwa plany skał i wodorostów, prawie w ciemności
  seabed(ctx, w, h - rise, time, mixHex(p.deepBottom, p.deepMid, 0.35), 0.9, 0, h);
  seabed(ctx, w, h - rise * 0.55, time, p.deepBottom, 1, 5, h);
}

function seabed(ctx: CanvasRenderingContext2D, w: number, h: number, time: number, color: string, scale: number, seed: number, bottom = h): void {
  const base = h - (seed ? 16 : 38) * scale;
  // łagodne pagórki piasku i skał (krzywe przez środki odcinków)
  const pts: [number, number][] = [];
  for (let x = -60; x <= w + 120; x += 60) {
    const n = seeded(seed * 100 + x / 60);
    const rock = seeded(seed + Math.floor((x + 600) / 260)) > 0.72 ? 22 * scale : 0;
    pts.push([x, base - n * 18 * scale - rock]);
  }
  ctx.fillStyle = color;
  ctx.beginPath();
  ctx.moveTo(-60, bottom);
  ctx.lineTo(pts[0]![0], pts[0]![1]);
  for (let i = 1; i < pts.length - 1; i += 1) {
    const [x, y] = pts[i]!;
    const [nx, ny] = pts[i + 1]!;
    ctx.quadraticCurveTo(x, y, (x + nx) / 2, (y + ny) / 2);
  }
  ctx.lineTo(w + 120, bottom);
  ctx.closePath();
  ctx.fill();
  // wodorosty: zwężające się, falujące liście w kępach
  for (let i = 0; i < Math.ceil(w / 140); i += 1) {
    const n = seeded(seed * 50 + i);
    if (n < 0.55) continue;
    const x0 = i * 140 + n * 80;
    for (let b = 0; b < 3; b += 1) {
      const x = x0 + (b - 1) * 7;
      const tall = (40 + seeded(seed * 70 + i * 3 + b) * 70) * scale;
      const bend = Math.sin(time * 0.7 + i + b * 0.8) * 9 * scale;
      const wid = (3 + n * 3) * scale;
      ctx.fillStyle = color;
      ctx.beginPath();
      ctx.moveTo(x - wid, base + 4);
      ctx.bezierCurveTo(x - wid + bend * 0.4, base - tall * 0.4, x + bend - wid * 0.6, base - tall * 0.75, x + bend * 1.3, base - tall);
      ctx.bezierCurveTo(x + bend + wid * 0.6, base - tall * 0.75, x + wid + bend * 0.4, base - tall * 0.4, x + wid, base + 4);
      ctx.closePath();
      ctx.fill();
    }
  }
}

/** Zawiesina w toni (śnieg morski): drobne, powoli opadające drobiny. */
export function drawMarineSnow(ctx: CanvasRenderingContext2D, w: number, top: number, h: number, time: number, count = 90): void {
  const depth = h - top;
  for (let i = 0; i < count; i += 1) {
    const speed = 3 + seeded(i + 5) * 6;
    const y = top + ((seeded(i + 7) * depth + time * speed) % depth);
    const x = seeded(i + 3) * w + Math.sin(time * 0.3 + i) * 8;
    const r = 0.6 + seeded(i + 9) * 1.4;
    ctx.fillStyle = `rgba(220,240,250,${0.12 + seeded(i + 11) * 0.25})`;
    ctx.beginPath();
    ctx.arc(x, y, r, 0, Math.PI * 2);
    ctx.fill();
  }
}

/** Lustro wody od spodu: jasna krawędź i srebrzysty pas odbicia. */
export function drawWaterline(ctx: CanvasRenderingContext2D, w: number, y: number, time: number, p: OceanPalette): void {
  const band = ctx.createLinearGradient(0, y - 4, 0, y + 22);
  band.addColorStop(0, rgba(p.glint, 0.0));
  band.addColorStop(0.15, rgba(p.glint, 0.3));
  band.addColorStop(1, rgba(p.deepTop, 0));
  ctx.fillStyle = band;
  ctx.beginPath();
  ctx.moveTo(0, waterlineY(0, y, time));
  for (let x = 0; x <= w + 8; x += 8) ctx.lineTo(x, waterlineY(x, y, time));
  for (let x = w + 8; x >= 0; x -= 8) ctx.lineTo(x, waterlineY(x, y, time) + 22);
  ctx.closePath();
  ctx.fill();
  ctx.strokeStyle = "rgba(255,255,255,0.75)";
  ctx.lineWidth = 1.4;
  ctx.beginPath();
  for (let x = 0; x <= w + 8; x += 8) {
    const yy = waterlineY(x, y, time);
    if (x === 0) ctx.moveTo(x, yy);
    else ctx.lineTo(x, yy);
  }
  ctx.stroke();
}

// ------------------------------------------------------------------------------------------------------------ statki

export type ShipKind = "container" | "yacht" | "trawler" | "schooner";

export interface ShipStyle {
  /** 1 = dziób w prawo, -1 = w lewo */
  dir?: 1 | -1;
  /** 0..1: przesłonięcie mgiełką (statki daleko) */
  haze?: number;
  /** kolor wyróżnienia: pas na kadłubie i proporczyk (szkuner w Zatoce = kolor agenta) */
  accent?: string;
  /** kołysanie w radianach */
  roll?: number;
  /** palące się światło na maszcie (agent myśli) */
  lamp?: boolean;
  time?: number;
  /** obrys żagli (szkuner): w kresce ołówkiem jasne płótno inaczej zlewa się z niebem */
  outline?: boolean;
}

const CONTAINER_COLORS = ["#9e4a33", "#2f5d7c", "#c49a45", "#6e7e86", "#3b6b4e", "#b8bcbf", "#7a3f5a", "#d0d4d6"];

function hullPath(ctx: CanvasRenderingContext2D, L: number, free: number, draft: number, bow: number, stern: number): void {
  // początek w środku linii wody, dziób w prawo
  ctx.beginPath();
  ctx.moveTo(-L / 2 + stern, draft);
  ctx.lineTo(L / 2 - bow * 1.2, draft);
  ctx.quadraticCurveTo(L / 2 - bow * 0.2, draft * 0.6, L / 2, -free);
  ctx.lineTo(-L / 2, -free);
  ctx.lineTo(-L / 2 + stern * 0.3, draft * 0.4);
  ctx.closePath();
}

/** Statek z boku, środek kadłuba na linii wody w (x, y), długość ``L`` px. */
export function drawShip(ctx: CanvasRenderingContext2D, kind: ShipKind, x: number, y: number, L: number, style: ShipStyle = {}): void {
  ctx.save();
  ctx.translate(x, y);
  ctx.rotate(style.roll ?? 0);
  ctx.scale(style.dir ?? 1, 1);
  // daleko = bledziej (mgiełka nad wodą)
  if (style.haze) ctx.globalAlpha *= 1 - Math.min(0.8, style.haze) * 0.6;
  if (kind === "container") container(ctx, L);
  else if (kind === "yacht") yacht(ctx, L);
  else if (kind === "trawler") trawler(ctx, L);
  else schooner(ctx, L, style.accent ?? "#c0392b", style.lamp ?? false, style.time ?? 0, style.outline ?? false);
  ctx.restore();
}

function container(ctx: CanvasRenderingContext2D, L: number): void {
  const free = L * 0.07;
  const draft = L * 0.06;
  // część podwodna (farba przeciwporostowa) i kadłub
  hullPath(ctx, L, free, draft, L * 0.06, L * 0.02);
  ctx.fillStyle = "#7d2a22";
  ctx.fill();
  ctx.save();
  ctx.clip();
  const hull = ctx.createLinearGradient(0, -free, 0, 0);
  hull.addColorStop(0, "#25313b");
  hull.addColorStop(1, "#151d24");
  ctx.fillStyle = hull;
  ctx.fillRect(-L, -free, L * 2, free + L * 0.004);
  ctx.fillStyle = "rgba(255,255,255,0.75)";
  ctx.fillRect(-L, -L * 0.004, L * 2, L * 0.006);
  ctx.restore();
  // kontenery
  const cw = L * 0.052;
  const ch = L * 0.026;
  for (let c = 0; c < 11; c += 1) {
    const cx = -L * 0.34 + c * cw * 1.04;
    const tiers = 3 + Math.round(seeded(c + 2) * 2) - (c === 0 ? 1 : 0);
    for (let t = 0; t < tiers; t += 1) {
      const color = CONTAINER_COLORS[Math.floor(seeded(c * 7 + t) * CONTAINER_COLORS.length)] ?? "#6e7e86";
      ctx.fillStyle = color;
      ctx.fillRect(cx, -free - (t + 1) * ch, cw, ch * 0.96);
      ctx.fillStyle = "rgba(0,0,0,0.18)";
      for (let k = 1; k < 4; k += 1) ctx.fillRect(cx + (cw * k) / 4, -free - (t + 1) * ch, cw * 0.012, ch * 0.96);
    }
  }
  // nadbudówka z oknami i komin na rufie
  const sx = -L * 0.47;
  const sw = L * 0.085;
  const sh = L * 0.15;
  const deck = ctx.createLinearGradient(sx, 0, sx + sw, 0);
  deck.addColorStop(0, "#d9dde0");
  deck.addColorStop(1, "#f4f5f6");
  ctx.fillStyle = deck;
  ctx.fillRect(sx, -free - sh, sw, sh);
  ctx.fillRect(sx - L * 0.01, -free - sh, sw + L * 0.03, L * 0.012);
  ctx.fillStyle = "#1d2a33";
  for (let r = 0; r < 5; r += 1) ctx.fillRect(sx + sw * 0.08, -free - sh + L * 0.018 + r * sh * 0.17, sw * 0.84, L * 0.007);
  ctx.fillStyle = "#3c4850";
  ctx.fillRect(sx + sw * 0.1, -free - sh - L * 0.045, sw * 0.42, L * 0.045);
  ctx.fillStyle = "#b23a2c";
  ctx.fillRect(sx + sw * 0.1, -free - sh - L * 0.045, sw * 0.42, L * 0.01);
  // maszt dziobowy
  ctx.strokeStyle = "#cfd4d7";
  ctx.lineWidth = Math.max(1, L * 0.004);
  ctx.beginPath();
  ctx.moveTo(L * 0.42, -free);
  ctx.lineTo(L * 0.42, -free - L * 0.07);
  ctx.stroke();
}

function sail(ctx: CanvasRenderingContext2D, pts: [number, number][], belly: number, tone = "#f7f5ee", edge = 0): void {
  const [a, b, c] = pts;
  if (!a || !b || !c) return;
  const g = ctx.createLinearGradient(a[0], 0, c[0], 0);
  g.addColorStop(0, tone);
  g.addColorStop(0.6, mixHex(tone, "#b9bcc0", 0.25));
  g.addColorStop(1, mixHex(tone, "#8f949a", 0.35));
  ctx.fillStyle = g;
  ctx.beginPath();
  ctx.moveTo(a[0], a[1]);
  ctx.quadraticCurveTo((a[0] + b[0]) / 2 + belly, (a[1] + b[1]) / 2, b[0], b[1]);
  ctx.lineTo(c[0], c[1]);
  ctx.closePath();
  ctx.fill();
  if (!edge) return;
  ctx.save();
  ctx.strokeStyle = "#2b1d12";
  ctx.lineWidth = edge;
  ctx.lineJoin = "round";
  ctx.stroke();
  ctx.restore();
}

function yacht(ctx: CanvasRenderingContext2D, L: number): void {
  const free = L * 0.06;
  const draft = L * 0.035;
  // kil z bulbem i płetwa sterowa (widoczne pod wodą)
  ctx.fillStyle = "#26323b";
  ctx.beginPath();
  ctx.moveTo(-L * 0.02, draft * 0.6);
  ctx.lineTo(L * 0.1, draft * 0.6);
  ctx.lineTo(L * 0.06, L * 0.2);
  ctx.lineTo(-L * 0.02, L * 0.2);
  ctx.closePath();
  ctx.fill();
  ctx.beginPath();
  ctx.ellipse(L * 0.02, L * 0.2, L * 0.09, L * 0.022, 0, 0, Math.PI * 2);
  ctx.fill();
  ctx.fillRect(-L * 0.36, draft * 0.4, L * 0.025, L * 0.09);
  hullPath(ctx, L, free, draft, L * 0.14, L * 0.03);
  const hull = ctx.createLinearGradient(0, -free, 0, draft);
  hull.addColorStop(0, "#ffffff");
  hull.addColorStop(0.7, "#dfe5ea");
  hull.addColorStop(1, "#1f2b33");
  ctx.fillStyle = hull;
  ctx.fill();
  ctx.fillStyle = "#1f4e79";
  ctx.fillRect(-L * 0.48, -free * 0.45, L * 0.86, free * 0.1);
  // nadbudówka
  ctx.fillStyle = "#eef1f3";
  ctx.beginPath();
  ctx.moveTo(-L * 0.2, -free);
  ctx.lineTo(-L * 0.16, -free - L * 0.04);
  ctx.lineTo(L * 0.08, -free - L * 0.04);
  ctx.lineTo(L * 0.14, -free);
  ctx.closePath();
  ctx.fill();
  ctx.fillStyle = "#2a3a46";
  ctx.fillRect(-L * 0.12, -free - L * 0.03, L * 0.18, L * 0.012);
  // maszt, bom i żagle
  const mast = -L * 0.02;
  const top = -free - L * 1.15;
  ctx.strokeStyle = "#b9c0c6";
  ctx.lineWidth = Math.max(1, L * 0.008);
  ctx.beginPath();
  ctx.moveTo(mast, -free);
  ctx.lineTo(mast, top);
  ctx.stroke();
  sail(ctx, [[mast + L * 0.01, top + L * 0.03], [-L * 0.4, -free - L * 0.1], [mast + L * 0.01, -free - L * 0.1]], -L * 0.06);
  ctx.strokeStyle = "#8e979e";
  ctx.beginPath();
  ctx.moveTo(mast, -free - L * 0.1);
  ctx.lineTo(-L * 0.42, -free - L * 0.1);
  ctx.stroke();
  sail(ctx, [[mast + L * 0.02, top + L * 0.12], [L * 0.44, -free - L * 0.02], [mast + L * 0.03, -free - L * 0.06]], L * 0.06, "#fbfaf6");
  ctx.strokeStyle = "rgba(60,70,80,0.6)";
  ctx.lineWidth = Math.max(0.5, L * 0.003);
  ctx.beginPath();
  ctx.moveTo(mast, top);
  ctx.lineTo(L * 0.47, -free);
  ctx.moveTo(mast, top);
  ctx.lineTo(-L * 0.47, -free);
  ctx.stroke();
}

function trawler(ctx: CanvasRenderingContext2D, L: number): void {
  const free = L * 0.1;
  const draft = L * 0.07;
  hullPath(ctx, L, free, draft, L * 0.12, L * 0.05);
  ctx.fillStyle = "#6a2b24";
  ctx.fill();
  ctx.save();
  ctx.clip();
  const hull = ctx.createLinearGradient(0, -free, 0, 0);
  hull.addColorStop(0, "#2c5f86");
  hull.addColorStop(1, "#1b3f5c");
  ctx.fillStyle = hull;
  ctx.fillRect(-L, -free, L * 2, free);
  ctx.fillStyle = "#eef0ee";
  ctx.fillRect(-L, -free, L * 2, L * 0.014);
  ctx.restore();
  // sterówka
  ctx.fillStyle = "#f1f2ef";
  ctx.fillRect(L * 0.05, -free - L * 0.13, L * 0.2, L * 0.13);
  ctx.fillStyle = "#24333d";
  for (let i = 0; i < 4; i += 1) ctx.fillRect(L * 0.07 + i * L * 0.045, -free - L * 0.11, L * 0.032, L * 0.035);
  // maszt z antenami, bramownica rufowa i wysięgniki
  ctx.strokeStyle = "#d8dbd6";
  ctx.lineWidth = Math.max(1, L * 0.012);
  ctx.beginPath();
  ctx.moveTo(L * 0.16, -free - L * 0.13);
  ctx.lineTo(L * 0.16, -free - L * 0.34);
  ctx.moveTo(L * 0.1, -free - L * 0.28);
  ctx.lineTo(L * 0.22, -free - L * 0.28);
  ctx.stroke();
  ctx.strokeStyle = "#e0b33c";
  ctx.lineWidth = Math.max(1, L * 0.016);
  ctx.beginPath();
  ctx.moveTo(-L * 0.42, -free);
  ctx.lineTo(-L * 0.38, -free - L * 0.24);
  ctx.lineTo(-L * 0.3, -free - L * 0.24);
  ctx.lineTo(-L * 0.28, -free);
  ctx.stroke();
  ctx.strokeStyle = "#9aa1a5";
  ctx.lineWidth = Math.max(0.6, L * 0.006);
  ctx.beginPath();
  ctx.moveTo(L * 0.16, -free - L * 0.2);
  ctx.lineTo(-L * 0.05, -free - L * 0.42);
  ctx.moveTo(L * 0.16, -free - L * 0.2);
  ctx.lineTo(L * 0.38, -free - L * 0.4);
  ctx.stroke();
}

function schooner(ctx: CanvasRenderingContext2D, L: number, accent: string, lamp: boolean, time: number, outline: boolean): void {
  const free = L * 0.08;
  const draft = L * 0.06;
  hullPath(ctx, L, free, draft, L * 0.16, L * 0.04);
  const hull = ctx.createLinearGradient(0, -free, 0, draft);
  hull.addColorStop(0, "#5b3b22");
  hull.addColorStop(0.55, "#3a2414");
  hull.addColorStop(1, "#1c120a");
  ctx.fillStyle = hull;
  ctx.fill();
  ctx.save();
  ctx.clip();
  ctx.fillStyle = "rgba(255,230,190,0.12)";
  for (let i = 1; i < 4; i += 1) ctx.fillRect(-L, -free + (i * free) / 4, L * 2, Math.max(0.5, L * 0.003));
  ctx.fillStyle = accent;
  ctx.fillRect(-L, -free + free * 0.12, L * 2, free * 0.18);
  ctx.restore();
  // bukszpryt, dwa maszty, żagle gaflowe i fok
  const masts = [-L * 0.12, L * 0.14];
  ctx.strokeStyle = "#2b1d12";
  ctx.lineWidth = Math.max(1, L * 0.012);
  ctx.beginPath();
  ctx.moveTo(L * 0.42, -free);
  ctx.lineTo(L * 0.62, -free - L * 0.08);
  for (const m of masts) {
    ctx.moveTo(m, -free);
    ctx.lineTo(m, -free - L * (m < 0 ? 0.86 : 0.78));
  }
  ctx.stroke();
  const tone = "#efe6d0";
  const edge = outline ? Math.max(1.5, L * 0.016) : 0;
  sail(ctx, [[masts[0]! + L * 0.01, -free - L * 0.8], [-L * 0.46, -free - L * 0.1], [masts[0]! + L * 0.01, -free - L * 0.08]], -L * 0.05, tone, edge);
  sail(ctx, [[masts[1]! + L * 0.01, -free - L * 0.72], [-L * 0.08, -free - L * 0.1], [masts[1]! + L * 0.01, -free - L * 0.08]], -L * 0.04, tone, edge);
  sail(ctx, [[masts[1]! + L * 0.02, -free - L * 0.7], [L * 0.6, -free - L * 0.08], [masts[1]! + L * 0.03, -free - L * 0.1]], L * 0.05, tone, edge);
  // proporczyk w kolorze wyróżnienia
  const wave = Math.sin(time * 6) * L * 0.012;
  ctx.fillStyle = accent;
  ctx.beginPath();
  ctx.moveTo(masts[0]!, -free - L * 0.86);
  ctx.quadraticCurveTo(masts[0]! - L * 0.1, -free - L * 0.86 + wave, masts[0]! - L * 0.2, -free - L * 0.84);
  ctx.lineTo(masts[0]!, -free - L * 0.82);
  ctx.closePath();
  ctx.fill();
  if (lamp) {
    // latarnia na maszcie: agent myśli
    const pulse = 0.6 + 0.4 * Math.sin(time * 5);
    const lx = masts[1]!;
    const ly = -free - L * 0.5;
    const g = ctx.createRadialGradient(lx, ly, 0, lx, ly, L * 0.16);
    g.addColorStop(0, `rgba(255,214,120,${0.85 * pulse})`);
    g.addColorStop(1, "rgba(255,214,120,0)");
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.arc(lx, ly, L * 0.16, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "#fff2c4";
    ctx.beginPath();
    ctx.arc(lx, ly, Math.max(1.5, L * 0.018), 0, Math.PI * 2);
    ctx.fill();
  }
}

// ---------------------------------------------------------------------------------------------------------------- ryby

/**
 * Ryba z boku: wrzecionowate ciało, ciemny grzbiet i srebrny brzuch, linia boczna, płetwy i ruchomy ogon.
 * ``len`` w px, ``dir`` 1 = w prawo. ``alpha`` przygasza ryby głębiej w toni.
 */
export function drawFish(ctx: CanvasRenderingContext2D, x: number, y: number, len: number, dir: number, time: number, p: OceanPalette, alpha = 1, phase = 0): void {
  const tail = Math.sin(time * 9 + phase) * 0.22;
  const hgt = len * 0.24;
  ctx.save();
  ctx.translate(x, y);
  ctx.scale(dir, 1);
  ctx.rotate(Math.sin(time * 1.3 + phase) * 0.05);
  ctx.globalAlpha *= alpha;
  const body = ctx.createLinearGradient(0, -hgt / 2, 0, hgt / 2);
  body.addColorStop(0, p.fishBack);
  body.addColorStop(0.45, mixHex(p.fishBack, p.fishBelly, 0.55));
  body.addColorStop(0.7, p.fishBelly);
  body.addColorStop(1, mixHex(p.fishBelly, "#ffffff", 0.3));
  // ogon (płetwa wcięta), obraca się u nasady
  ctx.save();
  ctx.translate(-len * 0.36, 0);
  ctx.rotate(tail);
  ctx.fillStyle = p.fishBack;
  ctx.beginPath();
  ctx.moveTo(0, 0);
  ctx.quadraticCurveTo(-len * 0.1, -hgt * 0.2, -len * 0.2, -hgt * 0.62);
  ctx.quadraticCurveTo(-len * 0.12, 0, -len * 0.2, hgt * 0.62);
  ctx.quadraticCurveTo(-len * 0.1, hgt * 0.2, 0, 0);
  ctx.fill();
  ctx.restore();
  // ciało
  ctx.fillStyle = body;
  ctx.beginPath();
  ctx.moveTo(len * 0.5, 0);
  ctx.bezierCurveTo(len * 0.42, -hgt * 0.55, len * 0.02, -hgt * 0.62, -len * 0.38, -hgt * 0.08);
  ctx.lineTo(-len * 0.38, hgt * 0.08);
  ctx.bezierCurveTo(len * 0.02, hgt * 0.6, len * 0.42, hgt * 0.5, len * 0.5, 0);
  ctx.fill();
  // płetwa grzbietowa i piersiowa
  ctx.fillStyle = rgba(p.fishBack, 0.85);
  ctx.beginPath();
  ctx.moveTo(len * 0.12, -hgt * 0.5);
  ctx.quadraticCurveTo(-len * 0.02, -hgt * 0.95, -len * 0.1, -hgt * 0.42);
  ctx.closePath();
  ctx.fill();
  ctx.fillStyle = rgba(p.fishBelly, 0.6);
  ctx.beginPath();
  ctx.moveTo(len * 0.22, hgt * 0.12);
  ctx.quadraticCurveTo(len * 0.1, hgt * 0.42 + tail * hgt, len * 0.04, hgt * 0.2);
  ctx.closePath();
  ctx.fill();
  // linia boczna, skrzela i oko
  ctx.strokeStyle = rgba(p.fishBack, 0.35);
  ctx.lineWidth = Math.max(0.5, len * 0.012);
  ctx.beginPath();
  ctx.moveTo(len * 0.3, -hgt * 0.08);
  ctx.quadraticCurveTo(0, -hgt * 0.02, -len * 0.34, 0);
  ctx.moveTo(len * 0.3, -hgt * 0.32);
  ctx.quadraticCurveTo(len * 0.26, 0, len * 0.31, hgt * 0.3);
  ctx.stroke();
  ctx.fillStyle = "#0b1216";
  ctx.beginPath();
  ctx.arc(len * 0.39, -hgt * 0.1, Math.max(0.8, len * 0.03), 0, Math.PI * 2);
  ctx.fill();
  ctx.fillStyle = "rgba(255,255,255,0.7)";
  ctx.beginPath();
  ctx.arc(len * 0.395, -hgt * 0.12, Math.max(0.3, len * 0.01), 0, Math.PI * 2);
  ctx.fill();
  ctx.restore();
}

export interface FishSchool {
  /** głębokość: 0 = tuż pod powierzchnią, 1 = przy dnie (ułamek toni) */
  depth: number;
  count: number;
  /** długość ryby w px przy szerokości 1400 px */
  size: number;
  speed: number;
  dir: 1 | -1;
  /** rozrzut ławicy w px */
  spread: number;
  seed: number;
}

/** Ławice dla ekranu „pół na pół”: drobne ryby głęboko, większe bliżej, kilka pojedynczych dużych. */
export const SCHOOLS: FishSchool[] = [
  { depth: 0.62, count: 26, size: 18, speed: 34, dir: 1, spread: 120, seed: 1 },
  { depth: 0.38, count: 16, size: 28, speed: 46, dir: -1, spread: 90, seed: 2 },
  { depth: 0.8, count: 30, size: 13, speed: 24, dir: -1, spread: 150, seed: 3 },
  { depth: 0.22, count: 3, size: 70, speed: 38, dir: 1, spread: 60, seed: 4 },
  { depth: 0.52, count: 2, size: 96, speed: 30, dir: -1, spread: 40, seed: 5 },
];

/** Ryba przestraszona kliknięciem: skąd i kiedy zaczęła uciekać oraz w którą stronę. */
export interface Scare {
  at: number;
  x0: number;
  y0: number;
  dir: 1 | -1;
}

/** Ryba narysowana w ostatniej klatce (do trafiania kliknięciem). */
export interface FishSpot {
  id: string;
  x: number;
  y: number;
  len: number;
}

/** Jak długo ryba ucieka, zanim wróci do ławicy (s). */
export const FLEE_SECONDS = 5;

/**
 * Rysuje ławice w pasie toni ``top..bottom``. Ryby przepływają przez całą szerokość i wracają z drugiej strony.
 * Ryba z wpisu w ``scared`` obraca się i ucieka z przyspieszeniem w nowym kierunku z szybkim ogonem, po
 * ``FLEE_SECONDS`` wraca do ławicy. Zwraca położenia ryb, żeby można je było trafić kliknięciem.
 */
export function drawSchools(ctx: CanvasRenderingContext2D, w: number, top: number, bottom: number, time: number, p: OceanPalette, scared?: Map<string, Scare>, schools: FishSchool[] = SCHOOLS): FishSpot[] {
  const scale = Math.max(0.6, Math.min(1.3, w / 1400));
  const spots: FishSpot[] = [];
  const ordered = [...schools].sort((a, b) => b.depth - a.depth);
  for (const s of ordered) {
    const span = w + s.spread * 2 + 400;
    const head = (time * s.speed * scale + seeded(s.seed) * span) % span;
    const centerY = top + (bottom - top) * s.depth;
    const alpha = 1 - s.depth * 0.55;
    for (let i = 0; i < s.count; i += 1) {
      const id = `${s.seed}:${i}`;
      const ox = (seeded(s.seed * 100 + i) - 0.5) * s.spread * 2;
      const oy = (seeded(s.seed * 200 + i) - 0.5) * s.spread * 0.7 + Math.sin(time * 0.8 + i + s.seed) * 6;
      const along = head + ox - s.spread - 200;
      let xx = s.dir === 1 ? along : w - along;
      let yy = centerY + oy;
      let dir: number = s.dir;
      let beat = 0;
      const len = s.size * scale * (0.85 + seeded(s.seed * 300 + i) * 0.3);
      const fright = scared?.get(id);
      if (fright) {
        const dt = time - fright.at;
        if (dt > FLEE_SECONDS) scared?.delete(id);
        else {
          dir = fright.dir;
          xx = fright.x0 + dir * (dt * 260 + dt * dt * 420) * scale;
          yy = fright.y0 + Math.sin(dt * 7) * 5;
          beat = dt * 14;
        }
      }
      if (xx < -len * 2 || xx > w + len * 2) continue;
      drawFish(ctx, xx, yy, len, dir, time + beat, p, alpha, i * 1.7 + s.seed);
      spots.push({ id, x: xx, y: yy, len });
    }
  }
  return spots;
}

/** Cień ryby widziany z góry pod powierzchnią (Zatoka): wydłużona ciemna plama z ruchomym ogonem. */
export function drawFishShadow(ctx: CanvasRenderingContext2D, x: number, y: number, len: number, angle: number, time: number, alpha: number): void {
  ctx.save();
  ctx.translate(x, y);
  ctx.rotate(angle);
  ctx.fillStyle = `rgba(4,22,36,${alpha})`;
  ctx.beginPath();
  ctx.ellipse(0, 0, len * 0.5, len * 0.13, 0, 0, Math.PI * 2);
  ctx.fill();
  ctx.translate(-len * 0.48, 0);
  ctx.rotate(Math.sin(time * 7 + x) * 0.35);
  ctx.beginPath();
  ctx.moveTo(0, 0);
  ctx.lineTo(-len * 0.2, -len * 0.12);
  ctx.lineTo(-len * 0.16, 0);
  ctx.lineTo(-len * 0.2, len * 0.12);
  ctx.closePath();
  ctx.fill();
  ctx.restore();
}
