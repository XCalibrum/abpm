// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Płaskie morze na canvasie (ekran logowania i tła poza aplikacją): nocne niebo z księżycem i wysepkami, widok pod
 * wodą (promienie światła, zawiesina, dno), statki (kontenerowiec, jacht, kuter, szkuner) i ryby, w przygaszonych
 * kolorach jak styl „Pingwiny”. Bez zewnętrznych obrazów i bez stanu: położenie wynika z czasu,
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
  haze: string;
}

/** Spokojna noc z księżycem, te same błękity co w Zatoce. */
export const DAY: OceanPalette = {
  skyTop: "#141f36",
  skyMid: "#283a58",
  skyHorizon: "#46607f",
  sunX: 0.78,
  sunY: 0.36,
  sunCore: "#dfe6ee",
  sunGlow: "#9fb6d0",
  cloud: "#8ea3bd",
  surfaceFar: "#3b657a",
  surfaceNear: "#14304a",
  glint: "#cfe0ee",
  deepTop: "#2f5a70",
  deepMid: "#173450",
  deepBottom: "#0a182a",
  ray: "#bcd6e6",
  haze: "#6d829c",
};

/** Zmierzch (strona logowania domenowego), przygaszony. */
export const DUSK: OceanPalette = {
  skyTop: "#232844",
  skyMid: "#554d6b",
  skyHorizon: "#a98a86",
  sunX: 0.24,
  sunY: 0.72,
  sunCore: "#ecd9bd",
  sunGlow: "#c99a80",
  cloud: "#b89a98",
  surfaceFar: "#6f6676",
  surfaceNear: "#18263c",
  glint: "#dcc3a8",
  deepTop: "#355268",
  deepMid: "#162e47",
  deepBottom: "#0a1626",
  ray: "#d8c6b8",
  haze: "#8f7f8c",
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
  // księżyc (o zmierzchu niskie słońce): tarcza z delikatną obwódką światła
  const sx = p.sunX * w;
  const sy = p.sunY * horizon;
  const core = Math.max(12, Math.min(w, 1600) * 0.018);
  ctx.fillStyle = rgba(p.sunGlow, 0.18);
  ctx.beginPath();
  ctx.arc(sx, sy, core * 1.9, 0, Math.PI * 2);
  ctx.fill();
  ctx.fillStyle = p.sunCore;
  ctx.beginPath();
  ctx.arc(sx, sy, core, 0, Math.PI * 2);
  ctx.fill();
  // chmury: płaskie kłęby wolno płynące w prawo
  ctx.fillStyle = rgba(p.cloud, 0.22);
  for (let i = 0; i < 5; i += 1) {
    const span = w + 600;
    const cx = ((seeded(i) * span + time * (3 + seeded(i + 9) * 4)) % span) - 300;
    const cy = horizon * (0.14 + seeded(i + 3) * 0.4);
    const cw = 50 + seeded(i + 5) * 90;
    ctx.beginPath();
    ctx.ellipse(cx, cy, cw, cw * 0.14, 0, 0, Math.PI * 2);
    ctx.ellipse(cx - cw * 0.1, cy - cw * 0.1, cw * 0.5, cw * 0.16, 0, 0, Math.PI * 2);
    ctx.fill();
  }
  // wysepki na horyzoncie
  ctx.fillStyle = rgba(p.haze, 0.55);
  for (const [at, height] of [[0.06, 0.3], [0.14, 0.18], [0.58, 0.16], [0.92, 0.26]] as const) {
    const x = at * w;
    const half = w * 0.06;
    const top = horizon - horizon * height;
    ctx.beginPath();
    ctx.moveTo(x - half, horizon);
    ctx.quadraticCurveTo(x - half * 0.4, top, x, top);
    ctx.quadraticCurveTo(x + half * 0.4, top, x + half, horizon);
    ctx.fill();
  }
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
  // promienie: kilka szerokich snopów, wolno się kołyszą
  const sx = p.sunX * w;
  const depth = h - top;
  const light = ctx.createLinearGradient(0, top, 0, top + depth * 0.75);
  light.addColorStop(0, rgba(p.ray, 0.09));
  light.addColorStop(1, rgba(p.ray, 0));
  ctx.fillStyle = light;
  for (let i = 0; i < 5; i += 1) {
    const base = sx + (seeded(i + 40) - 0.5) * w;
    const sway = Math.sin(time * (0.12 + seeded(i) * 0.1) + i * 1.7) * 40;
    const width = 30 + seeded(i + 20) * 60;
    const lean = (base - sx) * 0.35 + sway;
    ctx.beginPath();
    ctx.moveTo(base - width / 2, top);
    ctx.lineTo(base + width / 2, top);
    ctx.lineTo(base + lean + width * 1.4, top + depth * 0.75);
    ctx.lineTo(base + lean - width * 1.4, top + depth * 0.75);
    ctx.closePath();
    ctx.fill();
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

/** Lustro wody: jedna jasna, falująca linia z cienkim pasem pod spodem. */
export function drawWaterline(ctx: CanvasRenderingContext2D, w: number, y: number, time: number, p: OceanPalette): void {
  for (const [shift, width, alpha] of [[0, 2, 0.7], [9, 1.2, 0.22]] as const) {
    ctx.strokeStyle = rgba(p.glint, alpha);
    ctx.lineWidth = width;
    ctx.beginPath();
    for (let x = 0; x <= w + 8; x += 8) {
      const yy = waterlineY(x, y, time) + shift;
      if (x === 0) ctx.moveTo(x, yy);
      else ctx.lineTo(x, yy);
    }
    ctx.stroke();
  }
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
}

/** Jasna obwódka jak u pingwinów, żeby płaskie kształty odcinały się od nocnej wody. */
const EDGE = "rgba(223,232,242,0.65)";
const HULL = "#6f6259";
const SAIL = "#cbd6e2";

function shape(ctx: CanvasRenderingContext2D, fill: string, points: readonly (readonly [number, number])[]): void {
  ctx.fillStyle = fill;
  ctx.beginPath();
  points.forEach(([x, y], i) => (i === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y)));
  ctx.closePath();
  ctx.fill();
  ctx.stroke();
}

/** Statek z boku, środek kadłuba na linii wody w (x, y), długość ``L`` px, dziób w prawo. */
export function drawShip(ctx: CanvasRenderingContext2D, kind: ShipKind, x: number, y: number, L: number, style: ShipStyle = {}): void {
  const accent = style.accent ?? "#a8655f";
  ctx.save();
  ctx.translate(x, y);
  ctx.rotate(style.roll ?? 0);
  ctx.scale(style.dir ?? 1, 1);
  // daleko = bledziej (mgiełka nad wodą)
  if (style.haze) ctx.globalAlpha *= 1 - Math.min(0.8, style.haze) * 0.6;
  ctx.strokeStyle = EDGE;
  ctx.lineWidth = Math.max(1, L * 0.012);
  ctx.lineJoin = "round";
  if (kind === "container") {
    const colors = ["#8a6258", "#4f6d86", "#a48e66", "#6e7e86", "#56776a"];
    for (let i = 0; i < 9; i += 1) {
      const tall = L * (i % 3 === 1 ? 0.075 : 0.05);
      ctx.fillStyle = colors[(i * 3) % colors.length]!;
      ctx.fillRect(-L * 0.34 + i * L * 0.072, -L * 0.07 - tall, L * 0.064, tall);
    }
    shape(ctx, SAIL, [[-L * 0.46, -L * 0.07], [-L * 0.46, -L * 0.17], [-L * 0.38, -L * 0.17], [-L * 0.38, -L * 0.07]]);
    shape(ctx, "#4a5468", [[-L * 0.5, -L * 0.07], [L * 0.5, -L * 0.07], [L * 0.44, L * 0.035], [-L * 0.47, L * 0.035]]);
  } else if (kind === "trawler") {
    shape(ctx, SAIL, [[-L * 0.22, -L * 0.13], [-L * 0.22, -L * 0.3], [L * 0.04, -L * 0.3], [L * 0.1, -L * 0.13]]);
    ctx.beginPath();
    ctx.moveTo(L * 0.2, -L * 0.13);
    ctx.lineTo(L * 0.2, -L * 0.48);
    ctx.lineTo(L * 0.44, -L * 0.13);
    ctx.stroke();
    shape(ctx, "#56776a", [[-L * 0.48, -L * 0.13], [L * 0.5, -L * 0.15], [L * 0.38, L * 0.07], [-L * 0.42, L * 0.07]]);
  } else {
    const tall = kind === "yacht" ? 0.78 : 0.68;
    ctx.beginPath();
    ctx.moveTo(0, -L * 0.1);
    ctx.lineTo(0, -L * tall);
    ctx.stroke();
    // grot i fok
    shape(ctx, kind === "yacht" ? SAIL : "#d8cfbd", [[-L * 0.03, -L * (tall - 0.02)], [-L * 0.34, -L * 0.18], [-L * 0.03, -L * 0.18]]);
    shape(ctx, SAIL, [[L * 0.04, -L * (tall - 0.14)], [L * 0.3, -L * 0.18], [L * 0.04, -L * 0.18]]);
    shape(ctx, accent, [[0, -L * tall], [-L * 0.14, -L * (tall - 0.04)], [0, -L * (tall - 0.08)]]);
    shape(ctx, kind === "yacht" ? "#4a5468" : HULL, [[-L * 0.46, -L * 0.12], [L * 0.5, -L * 0.13], [L * 0.3, L * 0.055], [-L * 0.34, L * 0.055]]);
    ctx.fillStyle = accent;
    ctx.fillRect(-L * 0.4, -L * 0.07, L * 0.76, L * 0.022);
  }
  if (style.lamp) {
    ctx.fillStyle = "#f2cf7a";
    ctx.beginPath();
    ctx.arc(L * 0.4, -L * 0.2, L * 0.04, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.restore();
}

// ---------------------------------------------------------------------------------------------------------------- ryby

/** Przygaszone odcienie ryb, ta sama ryba ma zawsze ten sam. */
const FISH_HUES = [200, 170, 35, 350, 260] as const;

/**
 * Płaska ryba z boku z dużym okiem, jak w stylu „Pingwiny”. ``len`` w px, ``dir`` 1 = w prawo, ``alpha`` przygasza
 * ryby głębiej w toni.
 */
export function drawFish(ctx: CanvasRenderingContext2D, x: number, y: number, len: number, dir: number, time: number, alpha = 1, phase = 0): void {
  const tail = Math.sin(time * 9 + phase) * 0.22;
  const hgt = len * 0.42;
  ctx.save();
  ctx.translate(x, y);
  ctx.scale(dir, 1);
  ctx.rotate(Math.sin(time * 1.3 + phase) * 0.05);
  ctx.globalAlpha *= alpha;
  ctx.fillStyle = `hsl(${FISH_HUES[Math.floor(seeded(Math.floor(phase)) * FISH_HUES.length)]}, 30%, 58%)`;
  ctx.strokeStyle = EDGE;
  ctx.lineWidth = Math.max(0.8, len * 0.025);
  ctx.lineJoin = "round";
  ctx.save();
  ctx.translate(-len * 0.28, 0);
  ctx.rotate(tail);
  ctx.beginPath();
  ctx.moveTo(0, 0);
  ctx.lineTo(-len * 0.22, -hgt * 0.5);
  ctx.lineTo(-len * 0.16, 0);
  ctx.lineTo(-len * 0.22, hgt * 0.5);
  ctx.closePath();
  ctx.fill();
  ctx.stroke();
  ctx.restore();
  ctx.beginPath();
  ctx.ellipse(len * 0.08, 0, len * 0.4, hgt * 0.5, 0, 0, Math.PI * 2);
  ctx.fill();
  ctx.stroke();
  ctx.fillStyle = "#fff";
  ctx.beginPath();
  ctx.arc(len * 0.3, -hgt * 0.08, Math.max(1.2, len * 0.075), 0, Math.PI * 2);
  ctx.fill();
  ctx.fillStyle = "#10131c";
  ctx.beginPath();
  ctx.arc(len * 0.32, -hgt * 0.08, Math.max(0.7, len * 0.04), 0, Math.PI * 2);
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
export function drawSchools(ctx: CanvasRenderingContext2D, w: number, top: number, bottom: number, time: number, scared?: Map<string, Scare>, schools: FishSchool[] = SCHOOLS): FishSpot[] {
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
      drawFish(ctx, xx, yy, len, dir, time + beat, alpha, i * 1.7 + s.seed);
      spots.push({ id, x: xx, y: yy, len });
    }
  }
  return spots;
}
