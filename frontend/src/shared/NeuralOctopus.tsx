// SPDX-License-Identifier: LicenseRef-ABPM
import { readSeason, type Season } from "./season";
import { useEffect, useRef } from "react";

interface Node {
  x: number;
  y: number;
  /** punkt spoczynkowy w jednostkach sceny (głowa) albo parametry czułka */
  bx: number;
  by: number;
  tentacle: number;
  level: number;
  r: number;
  glow: number;
}

interface Pulse {
  edge: number;
  from: number;
  t: number;
  speed: number;
}

const TENTACLES = 8;
const LEVELS = 9;

type Point = [number, number];

/** Punkt rysunku 80x124 (jak w `ClipOctopus`) w jednostkach sceny. */
const unit = ([x, y]: Point): Point => [(x - 40) * 0.0096, (y - 25) * 0.0096 - 0.2];
const line = (a: Point, b: Point, n: number): Point[] => Array.from({ length: n }, (_, i) => [a[0] + ((b[0] - a[0]) * i) / n, a[1] + ((b[1] - a[1]) * i) / n]);
const arc = (cx: number, cy: number, r: number, from: number, to: number, n: number): Point[] =>
  Array.from({ length: n }, (_, i) => {
    const a = ((from + ((to - from) * i) / n) * Math.PI) / 180;
    return [cx + Math.cos(a) * r, cy + Math.sin(a) * r];
  });
const bezier = (p: [Point, Point, Point, Point], n: number): Point[] =>
  Array.from({ length: n }, (_, i) => {
    const t = (i + 1) / n;
    const w = [(1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t ** 2, t ** 3];
    const at = (axis: 0 | 1) => p.reduce((sum, q, j) => sum + q[axis] * (w[j] ?? 0), 0);
    return [at(0), at(1)];
  });

/** Długa macka w spinacz (dwie nitki węzłów) i po dwie krótkie z boków. */
function buildClip(add: (bx: number, by: number, r: number) => number, link: (a: number, b: number) => void, nearestHead: (i: number) => number) {
  const path: Point[] = [
    ...line([22, 40], [22, 98], 10),
    ...arc(40, 98, 18, 180, 0, 10),
    ...line([58, 98], [58, 64], 6),
    ...arc(46, 64, 12, 0, -180, 7),
    ...line([34, 64], [34, 93], 5),
    ...arc(40, 93, 6, 180, 0, 4),
    ...line([46, 93], [46, 74], 4),
    [46, 74],
  ];
  let prev: number[] = [];
  path.forEach((point, i) => {
    const before = path[Math.max(0, i - 1)]!;
    const after = path[Math.min(path.length - 1, i + 1)]!;
    const len = Math.hypot(after[0] - before[0], after[1] - before[1]) || 1;
    const normal: Point = [(before[1] - after[1]) / len, (after[0] - before[0]) / len];
    const pair = [-3, 3].map((off) => add(...unit([point[0] + normal[0] * off, point[1] + normal[1] * off]), 2.4));
    link(pair[0]!, pair[1]!);
    pair.forEach((n, side) => (prev.length ? link(prev[side]!, n) : link(nearestHead(n), n)));
    if (prev.length) link(prev[i % 2]!, pair[1 - (i % 2)]!);
    prev = pair;
  });
  const arms: [Point, Point, Point, Point][][] = [
    [[[21, 30], [10, 28], [3, 38], [5, 45]], [[5, 45], [7, 51], [14, 49], [12, 44]]],
    [[[22, 39], [14, 42], [9, 52], [11, 59]], [[11, 59], [13, 65], [19, 63], [17, 59]]],
  ];
  for (const arm of arms) {
    for (const mirrored of [false, true]) {
      let last: number | null = null;
      for (const [x, y] of [arm[0]![0], ...bezier(arm[0]!, 5), ...bezier(arm[1]!, 4)]) {
        const n = add(...unit([mirrored ? 80 - x : x, y]), 2.2);
        link(last ?? nearestHead(n), n);
        last = n;
      }
    }
  }
}

/** Siatka neuronowa w kształcie ośmiornicy: głowa z oczami i osiem falujących czułków, po połączeniach biegną impulsy. `clip`: macki w spinacz. */
function build(shape?: "clip") {
  const nodes: Node[] = [];
  const edges: [number, number][] = [];
  const add = (bx: number, by: number, tentacle: number, level: number, r: number) => nodes.push({ x: bx, y: by, bx, by, tentacle, level, r, glow: 0 });
  // głowa: pierścienie elipsy i środek
  const head: number[][] = [];
  for (const [k, count] of [[1, 16], [0.68, 10], [0.36, 5]] as const) {
    const ring: number[] = [];
    for (let i = 0; i < count; i++) {
      const a = (i / count) * Math.PI * 2 + (k === 0.68 ? 0.2 : 0);
      ring.push(nodes.length);
      add(Math.cos(a) * 0.22 * k, -0.2 + Math.sin(a) * 0.28 * k, -1, 0, k === 1 ? 2.6 : 2.2);
    }
    head.push(ring);
  }
  const center = nodes.length;
  add(0, -0.2, -1, 0, 2.4);
  const eyes = [nodes.length, nodes.length + 1];
  add(-0.08, -0.15, -1, 0, 5.2);
  add(0.08, -0.15, -1, 0, 5.2);
  const headIdx = nodes.map((_, i) => i);
  for (const i of headIdx) {
    for (const j of headIdx) {
      if (j <= i) continue;
      const a = nodes[i]!;
      const b = nodes[j]!;
      if (Math.hypot(a.bx - b.bx, a.by - b.by) < 0.125) edges.push([i, j]);
    }
  }
  void head;
  void center;
  void eyes;
  if (shape === "clip") {
    const nearestHead = (n: number) => {
      const dist = (i: number) => Math.hypot(nodes[i]!.bx - nodes[n]!.bx, nodes[i]!.by - nodes[n]!.by);
      return headIdx.reduce((best, i) => (dist(i) < dist(best) ? i : best), 0);
    };
    buildClip((bx, by, r) => add(bx, by, -1, 0, r) - 1, (a, b) => edges.push([a, b]), nearestHead);
    return { nodes, edges };
  }
  // czułki: łańcuchy węzłów od dolnej krawędzi głowy
  const firstOf: number[][] = [];
  for (let t = 0; t < TENTACLES; t++) {
    const row: number[] = [];
    const spread = t / (TENTACLES - 1) - 0.5;
    const base = { x: spread * 0.3, y: 0.07 - Math.abs(spread) * 0.04 };
    for (let l = 0; l < LEVELS; l++) {
      row.push(nodes.length);
      add(base.x, base.y, t, l + 1, Math.max(1.5, 3 - l * 0.18));
    }
    firstOf.push(row);
  }
  firstOf.forEach((row, t) => {
    row.slice(1).forEach((n, i) => edges.push([row[i]!, n]));
    // połączenie z głową: najbliższy węzeł głowy
    let best = 0;
    let dist = Infinity;
    const first = nodes[row[0]!]!;
    for (const i of headIdx) {
      const d = Math.hypot(nodes[i]!.bx - first.bx, nodes[i]!.by - first.by);
      if (d < dist) {
        dist = d;
        best = i;
      }
    }
    edges.push([best, row[0]!]);
    const next = firstOf[t + 1];
    if (next) for (let l = 0; l < 3; l += 1) edges.push([row[l]!, next[l]!]);
  });
  return { nodes, edges };
}

function place(nodes: Node[], time: number) {
  for (const n of nodes) {
    if (n.tentacle < 0) {
      const breathe = Math.sin(time * 0.9 + n.bx * 9) * 0.004;
      n.x = n.bx + breathe;
      n.y = n.by + Math.cos(time * 0.8 + n.by * 9) * 0.004;
      continue;
    }
    const spread = n.tentacle / (TENTACLES - 1) - 0.5;
    const t = n.level / LEVELS;
    const len = 0.5 + (1 - Math.abs(spread) * 1.6) * 0.1;
    const angle = spread * 2.5;
    const wave = Math.sin(time * 1.3 - t * 5 + n.tentacle * 0.9) * 0.06 * t;
    const curl = Math.sin(t * 3.2 + n.tentacle * 1.7) * 0.07 * t * t;
    n.x = n.bx + Math.sin(angle) * len * t + wave + curl;
    n.y = n.by + Math.cos(angle) * len * t * 0.8 + Math.abs(spread) * 0.06 * t * t + Math.cos(time * 1.1 + n.tentacle) * 0.012 * t;
  }
}

/** Kolor `#rrggbb` rozjaśniony ku bieli (ciemne barwy agentów muszą świecić na ciemnym tle), jako `r,g,b`. */
export function glowRgb(hex: string, lift = 0.4): string {
  const n = Number.parseInt(hex.replace("#", ""), 16);
  const ch = (shift: number) => Math.round(((n >> shift) & 255) * (1 - lift) + 255 * lift);
  return `${ch(16)},${ch(8)},${ch(0)}`;
}

export interface NeuroState {
  /** kolor siatki `r,g,b` (domyślnie akcent motywu) */
  rgb?: string;
  /** częstość impulsów 0..1 (0 = śpi) */
  energy?: number;
  /** `dead`: szarzeje i gaśnie, `hit`: czerwony błysk */
  tone?: "normal" | "hit" | "dead";
  /** zmiana wartości wyzwala serię impulsów (np. uderzenie macką) */
  burst?: number;
  /** dodatek wykonawcy (jak w stylu morskim) */
  accessory?: NeuroAccessory;
  /** wygląd oczu wykonawcy */
  eyes?: NeuroEyes;
}

export type NeuroAccessory = "none" | "glasses" | "hat" | "headphones" | "bowtie";
export type NeuroEyes = "normal" | "sleepy" | "star";

/** Dodatek rysowany na siatce (współrzędne w jednostkach sceny, `k` skaluje grubości). */
/** Czapka Mikołaja (Wigilia) albo kurczaczek (Wielkanoc) na siatce neuronowej. `beside`: obok czapki wykonawcy. */
function drawSeasonal(ctx: CanvasRenderingContext2D, season: Season, X: (u: number) => number, Y: (u: number) => number, s: number, k: number, beside = false) {
  ctx.save();
  if (season === "christmas") {
    ctx.translate(X(-0.02), Y(-0.43));
    ctx.rotate(-0.25);
    const w = 0.13 * s;
    const h = 0.2 * s;
    ctx.fillStyle = "#d32f2f";
    ctx.strokeStyle = "#ffcdd2";
    ctx.lineWidth = Math.max(1.5, 2 * k);
    ctx.beginPath();
    ctx.moveTo(-w, 0);
    ctx.quadraticCurveTo(-w * 0.4, -h * 1.2, w * 0.7, -h * 0.8);
    ctx.lineTo(w, 0);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
    // białe futerko z szarym brzegiem, widoczne także na jasnym tle
    ctx.fillStyle = "#fafafa";
    ctx.strokeStyle = "#b0bec5";
    ctx.lineWidth = Math.max(1, k);
    ctx.fillRect(-w * 1.05, -0.02 * s, w * 2.1, 0.045 * s);
    ctx.strokeRect(-w * 1.05, -0.02 * s, w * 2.1, 0.045 * s);
    ctx.beginPath();
    ctx.arc(w * 0.75, -h * 0.8, Math.max(3, 0.03 * s), 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();
  } else if (season === "easter") {
    ctx.translate(X(beside ? 0.1 : 0), Y(-0.45));
    const r = 0.07 * s;
    ctx.fillStyle = "#ffe45e";
    ctx.beginPath();
    ctx.arc(0, 0, r, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "#f08a24";
    ctx.beginPath();
    ctx.moveTo(r * 0.85, -r * 0.1);
    ctx.lineTo(r * 1.5, r * 0.1);
    ctx.lineTo(r * 0.85, r * 0.3);
    ctx.closePath();
    ctx.fill();
    ctx.fillStyle = "#3a2a10";
    ctx.beginPath();
    ctx.arc(r * 0.35, -r * 0.3, Math.max(1.2, r * 0.13), 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.restore();
}

/** `ink`: kolor tekstu motywu (okulary widać na jasnym i ciemnym tle), `festive`: świąteczna czapka w Wigilię. */
function drawAccessory(ctx: CanvasRenderingContext2D, kind: NeuroAccessory, X: (u: number) => number, Y: (u: number) => number, s: number, k: number, ink: string, festive = false) {
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  if (kind === "glasses") {
    ctx.strokeStyle = `rgb(${ink})`;
    ctx.lineWidth = Math.max(2, 3 * k);
    for (const dx of [-0.08, 0.08]) {
      ctx.beginPath();
      ctx.arc(X(dx), Y(-0.15), 0.06 * s, 0, Math.PI * 2);
      ctx.stroke();
    }
    ctx.beginPath();
    ctx.moveTo(X(-0.02), Y(-0.16));
    ctx.quadraticCurveTo(X(0), Y(-0.19), X(0.02), Y(-0.16));
    ctx.moveTo(X(-0.14), Y(-0.17));
    ctx.lineTo(X(-0.22), Y(-0.2));
    ctx.moveTo(X(0.14), Y(-0.17));
    ctx.lineTo(X(0.22), Y(-0.2));
    ctx.stroke();
  } else if (kind === "hat") {
    ctx.save();
    ctx.translate(X(-0.1), Y(-0.42));
    ctx.rotate(-0.3);
    const w = 0.12 * s;
    const h = 0.3 * s;
    ctx.fillStyle = "#7e57c2";
    ctx.strokeStyle = "#d1c4e9";
    ctx.lineWidth = Math.max(1.5, 2 * k);
    ctx.beginPath();
    ctx.moveTo(-w, 0);
    ctx.lineTo(0, -h);
    ctx.lineTo(w, 0);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
    const trim = festive ? "#fafafa" : "#ffd54f";
    const band = festive ? Math.max(5, 0.045 * s) : Math.max(2, 3 * k);
    ctx.beginPath();
    if (festive) {
      ctx.moveTo(-w * 1.1, 0);
      ctx.lineTo(w * 1.1, 0);
      // szary brzeg pod białym futerkiem, żeby było je widać na jasnym tle
      ctx.strokeStyle = "#b0bec5";
      ctx.lineWidth = band + Math.max(2, 2 * k);
      ctx.stroke();
    } else {
      ctx.moveTo(-w * 0.6, -h * 0.25);
      ctx.lineTo(w * 0.6, -h * 0.25);
    }
    ctx.strokeStyle = trim;
    ctx.lineWidth = band;
    ctx.stroke();
    ctx.fillStyle = trim;
    ctx.beginPath();
    ctx.arc(0, -h, Math.max(3, (festive ? 0.035 : 0.025) * s), 0, Math.PI * 2);
    ctx.fill();
    if (festive) {
      ctx.strokeStyle = "#b0bec5";
      ctx.lineWidth = Math.max(1, k);
      ctx.stroke();
    }
    ctx.restore();
  } else if (kind === "headphones") {
    ctx.strokeStyle = "#90a4ae";
    ctx.lineWidth = Math.max(3, 5 * k);
    ctx.beginPath();
    ctx.ellipse(X(0), Y(-0.2), 0.26 * s, 0.32 * s, 0, Math.PI, Math.PI * 2);
    ctx.stroke();
    ctx.fillStyle = "#546e7a";
    ctx.strokeStyle = "#cfd8dc";
    ctx.lineWidth = Math.max(1.5, 2 * k);
    for (const dx of [-0.26, 0.26]) {
      ctx.beginPath();
      ctx.roundRect(X(dx) - 0.02 * s, Y(-0.2) - 0.055 * s, 0.04 * s, 0.11 * s, 0.02 * s);
      ctx.fill();
      ctx.stroke();
    }
  } else if (kind === "bowtie") {
    ctx.fillStyle = "#e53935";
    ctx.strokeStyle = "#ffcdd2";
    ctx.lineWidth = Math.max(1.5, 2 * k);
    ctx.beginPath();
    ctx.moveTo(X(0), Y(0.01));
    ctx.lineTo(X(-0.11), Y(-0.05));
    ctx.lineTo(X(-0.11), Y(0.07));
    ctx.closePath();
    ctx.moveTo(X(0), Y(0.01));
    ctx.lineTo(X(0.11), Y(-0.05));
    ctx.lineTo(X(0.11), Y(0.07));
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
    ctx.fillStyle = "#b71c1c";
    ctx.beginPath();
    ctx.arc(X(0), Y(0.01), Math.max(2.5, 0.02 * s), 0, Math.PI * 2);
    ctx.fill();
  }
}

/** Gwiazdka zamiast źrenicy. */
function star(ctx: CanvasRenderingContext2D, x: number, y: number, r: number) {
  ctx.beginPath();
  for (let i = 0; i < 10; i++) {
    const a = -Math.PI / 2 + (i * Math.PI) / 5;
    const rr = i % 2 === 0 ? r : r * 0.45;
    ctx.lineTo(x + Math.cos(a) * rr, y + Math.sin(a) * rr);
  }
  ctx.closePath();
}

/** Siatka neuronowa w kształcie ośmiornicy. W scenie (`fit` > 1, `oy` ułamek wysokości) kolor i tempo zależą od stanu agenta. */
export function NeuralOctopus({ className, rgb, energy = 0.18, tone = "normal", burst = 0, accessory = "none", eyes = "normal", fit = 1, oy: oyFrac = 0.42, shape }: NeuroState & { className?: string; fit?: number; oy?: number; shape?: "clip" }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const live = useRef({ rgb, energy, tone, burst, accessory, eyes });
  live.current = { rgb, energy, tone, burst, accessory, eyes };
  useEffect(() => {
    const canvas = ref.current;
    const ctx = canvas?.getContext?.("2d");
    if (!canvas || !ctx) return;
    const { nodes, edges } = build(shape);
    // spinacz jest mały, więc oczy (węzły z r > 5) są większe
    if (shape === "clip") for (const n of nodes) if (n.r > 5) n.r = 9;
    // w spinaczu kształt tworzą same połączenia, więc są wyraźniejsze
    const edgeAlpha = shape === "clip" ? 0.45 : 0.2;
    const pulses: Pulse[] = [];
    const calm = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
    let w = 0;
    let h = 0;
    let frame = 0;
    let last = 0;
    const colors = () => {
      const css = getComputedStyle(canvas);
      const rgb = (name: string, fallback: string) => css.getPropertyValue(name).trim().replace(/\s+/g, ",") || fallback;
      return { accent: rgb("--accent", "25,103,210"), text: rgb("--text", "30,30,30") };
    };
    let palette = colors();
    let seenBurst = live.current.burst;
    const resize = () => {
      const dpr = window.devicePixelRatio || 1;
      w = canvas.clientWidth;
      h = canvas.clientHeight;
      canvas.width = Math.max(1, w * dpr);
      canvas.height = Math.max(1, h * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      palette = colors();
    };
    const observer = new ResizeObserver(resize);
    observer.observe(canvas);
    resize();

    const draw = (ms: number) => {
      const time = ms / 1000;
      const dt = Math.min(0.05, time - last);
      last = time;
      place(nodes, calm ? 2 : time);
      const s = Math.min(w * 0.7, h * 0.68) * fit;
      const ox = w / 2;
      const oy = h * oyFrac;
      const cur = live.current;
      const accent = cur.tone === "hit" ? "255,90,80" : cur.tone === "dead" ? "130,140,150" : cur.rgb ?? palette.accent;
      const mult = cur.tone === "dead" ? 0.45 : 1;
      if (cur.burst !== seenBurst) {
        seenBurst = cur.burst;
        for (let i = 0; i < 12; i++) pulses.push({ edge: Math.floor(Math.random() * edges.length), from: Math.random() < 0.5 ? 0 : 1, t: 0, speed: 1.6 + Math.random() });
      }
      // przy małych rozmiarach (dymek zapisu) węzły i impulsy maleją razem z rysunkiem
      const k = Math.max(0.3, Math.min(0.6, s / 250), s / 560);
      const pulseR = Math.min(5, Math.max(1.6, s * 0.014));
      const px = (n: Node) => ox + n.x * s;
      const py = (n: Node) => oy + n.y * s;
      ctx.clearRect(0, 0, w, h);
      ctx.lineWidth = 1;
      edges.forEach(([a, b]) => {
        const na = nodes[a]!;
        const nb = nodes[b]!;
        ctx.strokeStyle = `rgba(${accent},${(edgeAlpha + Math.min(0.5, (na.glow + nb.glow) * 0.4)) * mult})`;
        ctx.beginPath();
        ctx.moveTo(px(na), py(na));
        ctx.lineTo(px(nb), py(nb));
        ctx.stroke();
      });
      if (!calm) {
        if (cur.tone !== "dead" && pulses.length < 14 && Math.random() < cur.energy) {
          const edge = Math.floor(Math.random() * edges.length);
          pulses.push({ edge, from: Math.random() < 0.5 ? 0 : 1, t: 0, speed: 0.9 + Math.random() * 0.9 });
        }
        for (let i = pulses.length - 1; i >= 0; i--) {
          const p = pulses[i]!;
          p.t += dt * p.speed;
          const [a, b] = edges[p.edge]!;
          const from = nodes[p.from === 0 ? a : b]!;
          const toIndex = p.from === 0 ? b : a;
          const to = nodes[toIndex]!;
          if (p.t >= 1) {
            to.glow = 1;
            pulses.splice(i, 1);
            // impuls idzie dalej do losowego sąsiada
            const next = edges.map((e, idx) => ({ e, idx })).filter(({ e }) => e[0] === toIndex || e[1] === toIndex);
            const pick = next[Math.floor(Math.random() * next.length)];
            if (pick && Math.random() < 0.8) pulses.push({ edge: pick.idx, from: pick.e[0] === toIndex ? 0 : 1, t: 0, speed: 0.9 + Math.random() * 0.9 });
            continue;
          }
          const x = px(from) + (px(to) - px(from)) * p.t;
          const y = py(from) + (py(to) - py(from)) * p.t;
          const g = ctx.createRadialGradient(x, y, 0, x, y, pulseR);
          g.addColorStop(0, `rgba(${accent},0.95)`);
          g.addColorStop(1, `rgba(${accent},0)`);
          ctx.fillStyle = g;
          ctx.beginPath();
          ctx.arc(x, y, pulseR, 0, Math.PI * 2);
          ctx.fill();
        }
      }
      for (const n of nodes) {
        n.glow = Math.max(0, n.glow - dt * 1.6);
        const r = n.r * k * (1 + n.glow * 0.8);
        ctx.fillStyle = `rgba(${accent},${(0.55 + n.glow * 0.45) * mult})`;
        ctx.beginPath();
        ctx.arc(px(n), py(n), r, 0, Math.PI * 2);
        ctx.fill();
        if (n.r > 5) {
          const ex = px(n);
          const ey = py(n);
          if (cur.eyes === "star") {
            ctx.fillStyle = `rgba(255,179,0,${mult})`;
            star(ctx, ex, ey, r * 1.5);
            ctx.fill();
          } else {
            // oczy: jasne źrenice
            ctx.fillStyle = `rgba(${palette.text},0.9)`;
            ctx.beginPath();
            ctx.arc(ex + 1, ey + 1, r * 0.4, 0, Math.PI * 2);
            ctx.fill();
            if (cur.eyes === "sleepy") {
              // opuszczona powieka: górna połowa oka zakryta, kreska na środku
              ctx.fillStyle = `rgba(${accent},1)`;
              ctx.beginPath();
              ctx.arc(ex, ey, r * 1.05, Math.PI, Math.PI * 2);
              ctx.fill();
              ctx.strokeStyle = `rgba(${palette.text},0.95)`;
              ctx.lineWidth = Math.max(1.5, r * 0.3);
              ctx.beginPath();
              ctx.moveTo(ex - r, ey);
              ctx.lineTo(ex + r, ey);
              ctx.stroke();
            }
          }
        }
      }
      // sezonowy dodatek pod spodem, wybrany dodatek wykonawcy zawsze na wierzchu (czapka w Wigilię staje się świąteczna)
      const season = readSeason();
      const hat = cur.accessory === "hat";
      const festive = hat && season === "christmas";
      if ((season === "christmas" || season === "easter") && !festive) {
        ctx.save();
        ctx.globalAlpha = mult;
        drawSeasonal(ctx, season, (u) => ox + u * s, (u) => oy + u * s, s, k, hat);
        ctx.restore();
      }
      if (cur.accessory !== "none") {
        ctx.save();
        ctx.globalAlpha = mult;
        drawAccessory(ctx, cur.accessory, (u) => ox + u * s, (u) => oy + u * s, s, k, palette.text, festive);
        ctx.restore();
      }
      if (!calm) frame = requestAnimationFrame(draw);
    };
    frame = requestAnimationFrame(draw);
    return () => {
      cancelAnimationFrame(frame);
      observer.disconnect();
    };
  }, [fit, oyFrac, shape]);
  return <canvas ref={ref} aria-hidden className={className} />;
}
