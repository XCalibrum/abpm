// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Układ automatyczny procesu — adaptacja xbpm `editor/canvas/layout.ts` (M64): czysta funkcja
 * `spec → poole, tory, prostokąty kroków, trasy przejść, punkty „+”`. Ten sam graf daje zawsze ten sam układ.
 *
 * Układ poziomy (`horizontal`) to ten sam algorytm na zamienionych osiach (`HORIZONTAL`) i transpozycja wyniku:
 * poole są pasami jeden pod drugim, kroki idą w prawo. Opis niżej mówi o układzie pionowym.
 *
 * Pool = pionowa kolumna (kolejność jak w definicji, także pusty). Kroki idą w dół wg rangi (najdłuższa ścieżka
 * od startu w grafie bez powrotów); rozgałęzienia w poolu zajmują sąsiednie tory, scalenie wraca na tor
 * poprzednika. Zwroty do poprawki i inne powroty biegną kanałem na marginesie poola.
 * Zmiany względem xbpm: poole z definicji (nie z typu bloku), bez pod-bloków, zwijanie puli w widoku, punkty „+” także
 * pod krokami bez drogi dalej, nad startem i w pustym poolu; bloczek startowy (wyzwalacz) nad pierwszym krokiem.
 */
import { above, cut } from "./checkpoints";
import { isFoldEdge, loopBody, loopPairs } from "./loops";
import type { Edge, ProcessSpec, Step } from "./processApi";

export const LAYOUT = {
  nodeW: 216,
  nodeH: 64,
  trackGap: 32,
  poolPadX: 20,
  poolGap: 56,
  margin: 40,
  headerH: 56,
  topPad: 120,
  /** bloczek startowy nad pierwszym krokiem */
  startW: 40,
  startH: 40,
  startGap: 52,
  rowGap: 72,
  bottomPad: 72,
  emptyPoolW: 216 + 40,
  /** zwinięta pula: wąski pasek z nazwą i liczbą kroków */
  foldedW: 56,
  /** największy rozstaw portów, gdy z kroku wychodzi (albo do niego wchodzi) kilka przewodów */
  portSpread: 36,
  /** odstęp między równoległymi poziomymi odcinkami w jednej szczelinie między rzędami */
  laneStep: 14,
  /** zapas nad i pod skrajnym odcinkiem w szczelinie (strzałka i wyjście z portu) */
  laneMargin: 20,
  /** odstęp kolejnych kanałów powrotów na marginesie poola */
  gutterStep: 12,
  /** pas pętli: zapas wokół jej kroków i węższy pas dla pętli zagnieżdżonej */
  loopPad: 14,
  loopInset: 10,
  /** dodatkowe miejsce w szczelinie na linię punktu kontrolnego */
  lineGap: 56,
} as const;

/** Układ poziomy w liczeniu „pionowym”: szerokość to wysokość karty na ekranie i na odwrót. */
const HORIZONTAL = { ...LAYOUT, nodeW: 64, nodeH: 216, headerH: 200, rowGap: 128, emptyPoolW: 64 + 40 } as const;

export interface Rect {
  x: number;
  y: number;
  w: number;
  h: number;
}
export interface Pt {
  x: number;
  y: number;
}

export interface PoolPlace {
  id: string;
  stepIds: string[];
  tracks: number;
  rect: Rect;
  /** zwinięta (stan widoku): kroki nie są rysowane, przewody do nich wchodzą w pasek */
  folded?: boolean;
}

export interface StepPlace {
  id: string;
  pool: string;
  track: number;
  rank: number;
  rect: Rect;
}

export interface Route {
  id: string;
  path: string;
  back: boolean;
  label: Pt | null;
}

/** Miejsce wstawienia kroku: na przejściu, pod krokiem bez drogi dalej, nad startem albo w pustym poolu. */
export interface InsertPoint {
  key: string;
  x: number;
  y: number;
  /** pool, w którym leży punkt (podpowiedź dla nowego kroku) */
  pool: string;
  /** przejście, które nowy krok przecina */
  edge?: string;
  /** krok przed nowym (bez `edge` — dopisanie na końcu) */
  after?: string;
  /** krok po nowym (punkt nad startem) */
  before?: string;
  /** punkt „zmień tor”: krok, który można tu przenieść do `pool`, nie zmieniając kolejności (tylko podczas przeciągania) */
  move?: string;
}

/** Bloczek startowy: nad pierwszym krokiem (bez niego — nad pierwszym poolem), z przewodem do kroku. */
export interface StartPlace {
  rect: Rect;
  wire: string | null;
}

/** Pas pętli: od wiersza „Pętli” do wiersza jej końca, na całą szerokość procesu (kroki w środku mogą stać w wielu poolach). */
export interface LoopPlace {
  id: string;
  endId: string;
  rect: Rect;
  /** zagnieżdżenie (0 = pętla zewnętrzna), wewnętrzne pasy są węższe */
  depth: number;
  folded: boolean;
}

/** Linia punktu kontrolnego przez wszystkie poole, z miejscami przecięcia z przewodami. `y` to położenie wzdłuż
 * procesu, `x1`, `x2` i `crossings` w poprzek (w układzie poziomym linia stoi więc pionowo). */
export interface LinePlace {
  id: string;
  y: number;
  x1: number;
  x2: number;
  crossings: number[];
}

export interface Layout {
  start: StartPlace | null;
  lines: LinePlace[];
  loops: LoopPlace[];
  steps: Map<string, StepPlace>;
  pools: PoolPlace[];
  routes: Route[];
  points: InsertPoint[];
  width: number;
  height: number;
  horizontal: boolean;
}

// ---------------------------------------------------------------- graf

interface Graph {
  out: Map<string, Edge[]>;
  inc: Map<string, Edge[]>;
  back: Set<string>;
  dfs: Map<string, number>;
  rank: Map<string, number>;
}

/** Krawędzie powrotne (zwroty do poprawki zawsze; pozostałe — DFS od startu) i rangi (najdłuższa ścieżka). */
function analyze(spec: ProcessSpec): Graph {
  const ids = new Set(spec.steps.map((s) => s.id));
  const out = new Map<string, Edge[]>();
  const inc = new Map<string, Edge[]>();
  for (const s of spec.steps) {
    out.set(s.id, []);
    inc.set(s.id, []);
  }
  for (const e of spec.edges) {
    if (!ids.has(e.source) || !ids.has(e.target)) continue;
    out.get(e.source)?.push(e);
    inc.get(e.target)?.push(e);
  }
  const back = new Set(spec.edges.filter((e) => e.kind === "rework" || e.kind === "error").map((e) => e.id));
  const forward = (id: string) => (out.get(id) ?? []).filter((e) => !back.has(e.id));

  const roots = [...(spec.start && ids.has(spec.start) ? [spec.start] : []), ...spec.steps.filter((s) => (inc.get(s.id) ?? []).every((e) => back.has(e.id))).map((s) => s.id)];
  const dfs = new Map<string, number>();
  const state = new Map<string, 1 | 2>();
  const visit = (root: string) => {
    if (state.has(root)) return;
    const stack: { id: string; next: number }[] = [{ id: root, next: 0 }];
    state.set(root, 1);
    dfs.set(root, dfs.size);
    while (stack.length) {
      const top = stack[stack.length - 1] as { id: string; next: number };
      const edge = forward(top.id)[top.next];
      if (!edge) {
        state.set(top.id, 2);
        stack.pop();
        continue;
      }
      top.next += 1;
      const s = state.get(edge.target);
      if (s === 1) back.add(edge.id);
      else if (!s) {
        state.set(edge.target, 1);
        dfs.set(edge.target, dfs.size);
        stack.push({ id: edge.target, next: 0 });
      }
    }
  };
  for (const id of roots) visit(id);
  for (const s of spec.steps) visit(s.id); // cykle bez wejścia

  // Kahn z deterministycznym remisem (kolejność DFS)
  const indeg = new Map<string, number>();
  for (const s of spec.steps) indeg.set(s.id, (inc.get(s.id) ?? []).filter((e) => !back.has(e.id)).length);
  const dfsOf = (id: string) => dfs.get(id) ?? 0;
  const ready = spec.steps.filter((s) => indeg.get(s.id) === 0).map((s) => s.id);
  const rank = new Map<string, number>();
  while (ready.length) {
    ready.sort((a, b) => dfsOf(a) - dfsOf(b));
    const id = ready.shift() as string;
    if (!rank.has(id)) rank.set(id, 0);
    for (const e of out.get(id) ?? []) {
      if (back.has(e.id)) continue;
      rank.set(e.target, Math.max(rank.get(e.target) ?? 0, (rank.get(id) ?? 0) + 1));
      const left = (indeg.get(e.target) ?? 0) - 1;
      indeg.set(e.target, left);
      if (left === 0) ready.push(e.target);
    }
  }
  return { out, inc, back, dfs, rank };
}

// ---------------------------------------------------------------- trasy

const right = (r: Rect) => r.x + r.w;
const bottom = (r: Rect) => r.y + r.h;

function hits(a: Pt, b: Pt, r: Rect, pad = 4): boolean {
  const [x1, x2] = [Math.min(a.x, b.x), Math.max(a.x, b.x)];
  const [y1, y2] = [Math.min(a.y, b.y), Math.max(a.y, b.y)];
  return x2 > r.x - pad && x1 < right(r) + pad && y2 > r.y - pad && y1 < bottom(r) + pad;
}

/** Ścieżka SVG łamana ortogonalnie z zaokrąglonymi zagięciami. */
export function roundedPath(points: readonly Pt[], radius = 10): string {
  if (!points.length) return "";
  const first = points[0] as Pt;
  let d = `M ${first.x} ${first.y}`;
  for (let i = 1; i < points.length; i += 1) {
    const prev = points[i - 1] as Pt;
    const cur = points[i] as Pt;
    const next = points[i + 1];
    if (!next) {
      d += ` L ${cur.x} ${cur.y}`;
      continue;
    }
    const len1 = Math.abs(cur.x - prev.x) + Math.abs(cur.y - prev.y);
    const len2 = Math.abs(next.x - cur.x) + Math.abs(next.y - cur.y);
    const r = Math.min(radius, len1 / 2, len2 / 2);
    if (r < 1) {
      d += ` L ${cur.x} ${cur.y}`;
      continue;
    }
    const a = { x: cur.x - Math.sign(cur.x - prev.x) * r, y: cur.y - Math.sign(cur.y - prev.y) * r };
    const b = { x: cur.x + Math.sign(next.x - cur.x) * r, y: cur.y + Math.sign(next.y - cur.y) * r };
    d += ` L ${a.x} ${a.y} Q ${cur.x} ${cur.y} ${b.x} ${b.y}`;
  }
  return d;
}

function dedupe(points: Pt[]): Pt[] {
  const out: Pt[] = [];
  for (const p of points) {
    const last = out[out.length - 1];
    if (!last || last.x !== p.x || last.y !== p.y) out.push(p);
  }
  return out.filter((p, i) => {
    const a = out[i - 1];
    const b = out[i + 1];
    return !a || !b || !((a.x === p.x && p.x === b.x) || (a.y === p.y && p.y === b.y));
  });
}

/** Kolejne odcinki w szczelinie: środek, potem na przemian niżej i wyżej (0, +1, −1, +2, …) × `laneStep`. */
const offsetFor = (k: number) => (k === 0 ? 0 : k % 2 ? Math.ceil(k / 2) : -k / 2) * LAYOUT.laneStep;

/** Wysokość szczeliny, w której zmieści się `n` równoległych odcinków rozłożonych wg `offsetFor`. */
export const gapHeight = (n: number, min: number = LAYOUT.rowGap) => Math.max(min, 2 * (Math.ceil(Math.max(0, n - 1) / 2) * LAYOUT.laneStep + LAYOUT.laneMargin));

// ---------------------------------------------------------------- układ

const NONE: ReadonlySet<string> = new Set();

/**
 * `folded`: pule zwinięte w widoku (wąski pasek, kroki w pasku tylko jako cele przewodów). `foldedLoops`: pętle zwinięte
 * w widoku (definicja przychodzi już bez ich środka, zob. `foldLoops`), tu tylko znacznik na pasie.
 */
export function computeLayout(spec: ProcessSpec, folded: ReadonlySet<string> = NONE, foldedLoops: ReadonlySet<string> = NONE, horizontal = false): Layout {
  const D = horizontal ? HORIZONTAL : LAYOUT;
  const swap = (p: Pt): Pt => (horizontal ? { x: p.y, y: p.x } : p);
  const turn = (r: Rect): Rect => (horizontal ? { x: r.y, y: r.x, w: r.h, h: r.w } : r);
  const g = analyze(spec);
  // ---- linie punktów kontrolnych: wszystko pod linią stoi w rzędach niżej niż wszystko nad nią
  const lines = (spec.checkpoints ?? [])
    .map((point) => ({ id: point.id, over: above(spec, point), cut: new Set(cut(spec, point).map((e) => e.id)) }))
    .filter((l) => l.cut.size > 0)
    .sort((a, b) => a.over.size - b.over.size);
  for (const line of lines) {
    const last = Math.max(...[...line.over].map((id) => g.rank.get(id) ?? 0));
    const below = spec.steps.filter((s) => !line.over.has(s.id));
    const shift = last + 1 - Math.min(...below.map((s) => g.rank.get(s.id) ?? 0));
    if (shift > 0) for (const s of below) g.rank.set(s.id, (g.rank.get(s.id) ?? 0) + shift);
  }
  const dfsOf = (id: string) => g.dfs.get(id) ?? 0;
  const rankOf = (id: string) => g.rank.get(id) ?? 0;
  const poolIds = spec.pools.map((p) => p.id);
  const known = new Set(poolIds);
  // krok bez istniejącego poola rysujemy w pierwszym (walidacja i tak go zgłasza)
  const poolOf = (s: Step) => (known.has(s.pool) ? s.pool : (poolIds[0] ?? ""));

  // ---- tory w poolu
  const track = new Map<string, number>();
  const occ = new Map<string, Map<number, Set<number>>>();
  const trackCount = new Map<string, number>();
  const sorted = [...spec.steps].sort((a, b) => rankOf(a.id) - rankOf(b.id) || dfsOf(a.id) - dfsOf(b.id));
  const stepById = new Map(spec.steps.map((s) => [s.id, s]));
  for (const step of sorted) {
    const id = step.id;
    const pk = poolOf(step);
    const rank = rankOf(id);
    const preds = (g.inc.get(id) ?? []).filter((e) => !g.back.has(e.id) && track.has(e.source) && poolOf(stepById.get(e.source) as Step) === pk);
    preds.sort((a, b) => (track.get(a.source) ?? 0) - (track.get(b.source) ?? 0) || rankOf(b.source) - rankOf(a.source));
    const pref = preds.length ? (track.get((preds[0] as Edge).source) as number) : 0;
    const used = occ.get(pk) ?? new Map<number, Set<number>>();
    occ.set(pk, used);
    const count = trackCount.get(pk) ?? 0;
    const free = (k: number) => {
      const same = preds.filter((e) => track.get(e.source) === k);
      const lo = same.length ? Math.max(...same.map((e) => rankOf(e.source))) : rank - 1;
      const taken = used.get(k);
      if (!taken) return true;
      for (let r = lo + 1; r <= rank; r += 1) if (taken.has(r)) return false;
      return true;
    };
    const candidates: number[] = [];
    for (let k = pref; k < count; k += 1) candidates.push(k);
    for (let k = pref - 1; k >= 0; k -= 1) candidates.push(k);
    candidates.push(count);
    const chosen = candidates.find(free) ?? count;
    track.set(id, chosen);
    if (!used.has(chosen)) used.set(chosen, new Set());
    used.get(chosen)?.add(rank);
    trackCount.set(pk, Math.max(count, chosen + 1));
  }

  // ---- rzędy
  const maxRank = Math.max(0, ...spec.steps.map((s) => rankOf(s.id)));
  // górne oszacowanie liczby poziomych odcinków w szczelinie pod rangą r (bez zależności od trasowania):
  // przejścia zaczynające się w r, dłuższe przejścia kończące się w r + 1, powroty po obu stronach
  const lanes = new Map<number, Set<string>>();
  const lane = (r: number, id: string) => r >= 0 && r < maxRank && lanes.set(r, (lanes.get(r) ?? new Set()).add(id));
  for (const e of spec.edges) {
    if (!g.rank.has(e.source) || !g.rank.has(e.target)) continue;
    const [sr, tr] = [rankOf(e.source), rankOf(e.target)];
    lane(sr, e.id);
    lane(tr - 1, e.id);
  }
  const lineRanks = new Map(lines.map((l) => [l.id, Math.max(...[...l.over].map((id) => rankOf(id)))]));
  const wireGap = Array.from({ length: Math.max(0, maxRank) }, (_, r) => gapHeight(lanes.get(r)?.size ?? 0, D.rowGap));
  const gapH = wireGap.map((h, r) => ([...lineRanks.values()].includes(r) ? h + D.lineGap : h));
  const tops = [D.headerH + D.topPad];
  for (let r = 1; r <= maxRank; r += 1) tops.push((tops[r - 1] as number) + D.nodeH + (gapH[r - 1] as number));
  const rowTop = (r: number) => (r <= maxRank ? (tops[Math.max(0, r)] as number) : (tops[maxRank] as number) + (r - maxRank) * (D.nodeH + D.rowGap));
  const totalH = rowTop(maxRank) + D.nodeH + D.bottomPad + D.nodeH / 2;

  // ---- poole i kroki
  const pools: PoolPlace[] = [];
  const steps = new Map<string, StepPlace>();
  let x = D.margin;
  for (const pid of poolIds) {
    const members = sorted.filter((s) => poolOf(s) === pid);
    const tracks = trackCount.get(pid) ?? 1;
    const fold = folded.has(pid);
    const w = fold ? D.foldedW : members.length ? tracks * D.nodeW + (tracks - 1) * D.trackGap + 2 * D.poolPadX : D.emptyPoolW;
    pools.push({ id: pid, stepIds: members.map((s) => s.id), tracks, rect: { x, y: 0, w, h: totalH }, ...(fold ? { folded: true } : {}) });
    if (fold) {
      // krok zwiniętej puli = wąski prostokąt w pasku na wysokości swojego rzędu (tylko cel i źródło przewodów)
      for (const s of members) steps.set(s.id, { id: s.id, pool: pid, track: 0, rank: rankOf(s.id), rect: { x: x + 8, y: rowTop(rankOf(s.id)), w: D.foldedW - 16, h: D.nodeH } });
      x += w + D.poolGap;
      continue;
    }
    for (const s of members) {
      const t = track.get(s.id) ?? 0;
      const rank = rankOf(s.id);
      steps.set(s.id, { id: s.id, pool: pid, track: t, rank, rect: { x: x + D.poolPadX + t * (D.nodeW + D.trackGap), y: rowTop(rank), w: D.nodeW, h: D.nodeH } });
    }
    x += w + D.poolGap;
  }
  const width = x - D.poolGap + D.margin;
  const poolById = new Map(pools.map((p) => [p.id, p]));

  // ---- trasy
  const places = [...steps.values()];
  // przewody biegną w górnej części szczeliny, linia punktu pod nimi
  const gapY = (afterRank: number) => rowTop(afterRank) + D.nodeH + (wireGap[afterRank] ?? D.rowGap) / 2;
  const lineY = (id: string) => rowTop(lineRanks.get(id) as number) + D.nodeH + (wireGap[lineRanks.get(id) as number] ?? 0) + D.lineGap / 2 - 10;
  const crossed = new Map<string, number[]>(lines.map((l) => [l.id, []]));
  const gapUse = new Map<number, number>();
  const gutterUse = new Map<string, number>();
  const portX = (rect: Rect, index: number, total: number) => {
    const spread = total > 1 ? Math.min(D.portSpread, (rect.w - 28) / (total - 1)) : 0;
    const raw = rect.x + rect.w / 2 + (index - (total - 1) / 2) * spread;
    return Math.max(rect.x + 14, Math.min(right(rect) - 14, raw));
  };
  const outPorts = new Map<string, number>();
  const inPorts = new Map<string, number>();
  const centerX = (id: string) => {
    const r = (steps.get(id) as StepPlace).rect;
    return r.x + r.w / 2;
  };
  for (const s of spec.steps) {
    if (!steps.has(s.id)) continue;
    const rect = (steps.get(s.id) as StepPlace).rect;
    const fwd = (g.out.get(s.id) ?? []).filter((e) => !g.back.has(e.id) && steps.has(e.target));
    [...fwd].sort((a, b) => centerX(a.target) - centerX(b.target)).forEach((e, i, all) => outPorts.set(e.id, portX(rect, i, all.length)));
    const ins = (g.inc.get(s.id) ?? []).filter((e) => steps.has(e.source) && (!g.back.has(e.id) || steps.get(e.source)?.pool !== s.pool));
    [...ins].sort((a, b) => centerX(a.source) - centerX(b.source)).forEach((e, i, all) => inPorts.set(e.id, portX(rect, i, all.length)));
  }
  const blockers = (a: string, b: string) => places.filter((p) => p.id !== a && p.id !== b).map((p) => p.rect);
  const collisions = (pts: Pt[], rects: Rect[]) => {
    let c = 0;
    for (let i = 1; i < pts.length; i += 1) for (const r of rects) if (hits(pts[i - 1] as Pt, pts[i] as Pt, r)) c += 1;
    return c;
  };
  const peekGap = (r: number) => gapY(r) + offsetFor(gapUse.get(r) ?? 0);
  const takeGap = (r: number) => {
    const k = gapUse.get(r) ?? 0;
    gapUse.set(r, k + 1);
    return gapY(r) + offsetFor(k);
  };
  const gutter = (key: string, side: "l" | "r", take: boolean) => {
    const id = `${key}:${side}`;
    const k = gutterUse.get(id) ?? 0;
    if (take) gutterUse.set(id, k + 1);
    const pool = poolById.get(key) as PoolPlace;
    const step = 12 + (k % 4) * D.gutterStep;
    return side === "r" ? right(pool.rect) + step : pool.rect.x - step;
  };

  const routes: Route[] = [];
  const points: InsertPoint[] = [];
  const isFolded = (pool: string) => folded.has(pool);
  for (const edge of spec.edges) {
    const s = steps.get(edge.source);
    const t = steps.get(edge.target);
    if (!s || !t) continue;
    const isBack = g.back.has(edge.id);
    const samePool = s.pool === t.pool;
    let pts: Pt[];
    if (!isBack) {
      const S = { x: outPorts.get(edge.id) ?? s.rect.x + s.rect.w / 2, y: bottom(s.rect) };
      const T = { x: inPorts.get(edge.id) ?? t.rect.x + t.rect.w / 2, y: t.rect.y };
      const rects = blockers(s.id, t.id);
      if (S.x === T.x && collisions([S, T], rects) === 0) pts = [S, T];
      else if (t.rank - s.rank === 1) {
        const yy = takeGap(s.rank);
        pts = [S, { x: S.x, y: yy }, { x: T.x, y: yy }, T];
      } else {
        const ya = peekGap(s.rank);
        const yb = peekGap(t.rank - 1);
        const cx = right(s.rect) + D.trackGap / 2;
        const options: { pts: Pt[]; ranks: number[] }[] = [];
        if (S.x !== T.x) {
          options.push({ pts: [S, { x: S.x, y: ya }, { x: T.x, y: ya }, T], ranks: [s.rank] });
          options.push({ pts: [S, { x: S.x, y: yb }, { x: T.x, y: yb }, T], ranks: [t.rank - 1] });
        }
        options.push({ pts: [S, { x: S.x, y: ya }, { x: cx, y: ya }, { x: cx, y: yb }, { x: T.x, y: yb }, T], ranks: [s.rank, t.rank - 1] });
        let best = options[0] as (typeof options)[number];
        let bestScore = Infinity;
        for (const o of options) {
          const score = collisions(o.pts, rects);
          if (score < bestScore) [best, bestScore] = [o, score];
          if (score === 0) break;
        }
        best.ranks.forEach(takeGap);
        pts = best.pts;
      }
    } else {
      // powrót: z boku kroku kanałem na marginesie poola; gdy poziomy odcinek przecina sąsiedni tor —
      // wyjście dołem i wejście od góry szczelinami między rzędami
      const sPool = poolById.get(s.pool) as PoolPlace;
      const tPool = poolById.get(t.pool) as PoolPlace;
      const side: "l" | "r" = samePool || tPool.rect.x > sPool.rect.x ? "r" : "l";
      const cx = gutter(s.pool, side, false);
      const rects = blockers(s.id, t.id);
      const sy = s.rect.y + s.rect.h / 2;
      let direct: Pt[];
      if (samePool) {
        const ty = t.rect.y + t.rect.h / 2;
        direct = [
          { x: right(s.rect), y: sy },
          { x: cx, y: sy },
          { x: cx, y: ty },
          { x: right(t.rect), y: ty },
        ];
      } else {
        const exit = side === "r" ? right(s.rect) : s.rect.x;
        const tx = inPorts.get(edge.id) ?? t.rect.x + t.rect.w / 2;
        const yy = t.rank > 0 ? peekGap(t.rank - 1) : D.headerH + 14;
        direct = [{ x: exit, y: sy }, { x: cx, y: sy }, { x: cx, y: yy }, { x: tx, y: yy }, { x: tx, y: t.rect.y }];
      }
      if (collisions(direct, rects) === 0) {
        gutter(s.pool, side, true);
        if (!samePool && t.rank > 0) takeGap(t.rank - 1);
        pts = direct;
      } else {
        const scx = s.rect.x + s.rect.w / 2 + 10;
        const tcx = samePool ? t.rect.x + t.rect.w / 2 - 10 : (inPorts.get(edge.id) ?? t.rect.x + t.rect.w / 2);
        const ya = peekGap(s.rank);
        const yb = t.rank > 0 ? peekGap(t.rank - 1) : D.headerH + 14;
        gutter(s.pool, side, true);
        takeGap(s.rank);
        if (t.rank > 0) takeGap(t.rank - 1);
        pts = [{ x: scx, y: bottom(s.rect) }, { x: scx, y: ya }, { x: cx, y: ya }, { x: cx, y: yb }, { x: tcx, y: yb }, { x: tcx, y: t.rect.y }];
      }
    }
    pts = dedupe(pts);
    for (const line of lines) {
      if (!line.cut.has(edge.id)) continue;
      const y = lineY(line.id);
      const at = pts.findIndex((b, i) => i > 0 && Math.min((pts[i - 1] as Pt).y, b.y) <= y && Math.max((pts[i - 1] as Pt).y, b.y) >= y && (pts[i - 1] as Pt).x === b.x);
      if (at > 0) crossed.get(line.id)?.push((pts[at] as Pt).x);
    }

    // punkt „+” na najdłuższym pionowym odcinku, etykieta na najdłuższym poziomym
    let plus: Pt | null = null;
    let label: Pt | null = null;
    let bestV = -1;
    let bestH = -1;
    for (let i = 1; i < pts.length; i += 1) {
      const a = pts[i - 1] as Pt;
      const b = pts[i] as Pt;
      const len = Math.abs(a.x - b.x) + Math.abs(a.y - b.y);
      if (a.x === b.x && len >= bestV) [bestV, plus] = [len, { x: a.x, y: (a.y + b.y) / 2 }];
      else if (a.y === b.y && len >= bestH) [bestH, label] = [len, { x: (a.x + b.x) / 2, y: a.y }];
    }
    if (isBack && plus) {
      // pętla: etykieta na pionowym kanale, na wysokości rzędu kroków pośrodku (w szczelinach biegną poziome odcinki innych przewodów)
      label = plus;
      const [lo, hi] = [Math.min(s.rank, t.rank), Math.max(s.rank, t.rank)];
      let best = Infinity;
      for (let r = lo + 1; r < hi; r += 1) {
        const y = rowTop(r) + D.nodeH / 2;
        if (Math.abs(y - plus.y) < best && Math.abs(y - plus.y) < bestV / 2) [best, label] = [Math.abs(y - plus.y), { x: plus.x, y }];
      }
    }
    const aside = (p: Pt): Pt => (horizontal ? { x: p.x - 18, y: p.y } : { x: p.x, y: p.y - 22 });
    if (!label && plus) label = aside(plus);
    if (!isBack && label && plus && Math.abs(label.x - plus.x) < (horizontal ? 18 : 40) && Math.abs(label.y - plus.y) < (horizontal ? 60 : 22)) label = aside(label);
    routes.push({ id: edge.id, path: roundedPath(pts.map(swap)), back: isBack, label });
    if (!isBack && plus && bestV >= 24 && !isFolded(s.pool) && !isFolded(t.pool) && !isFoldEdge(edge.id)) points.push({ key: `edge:${edge.id}`, ...plus, pool: s.pool === t.pool ? s.pool : t.pool, edge: edge.id });
  }

  // ---- „+” pod krokami bez drogi dalej (bramka: kolejna gałąź), nad startem, w pustych poolach
  for (const step of spec.steps) {
    const place = steps.get(step.id);
    if (!place || step.kind === "end" || isFolded(place.pool)) continue;
    const hasNext = (g.out.get(step.id) ?? []).some((e) => e.kind === "next");
    const forks = step.kind === "gate" || step.kind === "fork";
    if (hasNext && !forks) continue;
    const dx = forks && hasNext ? place.rect.w / 2 - 16 : 0;
    points.push({ key: `after:${step.id}`, x: place.rect.x + place.rect.w / 2 + dx, y: bottom(place.rect) + 30, pool: place.pool, after: step.id });
  }
  const start = spec.start ? steps.get(spec.start) : undefined;
  if (start && !isFolded(start.pool)) points.push({ key: `before:${start.id}`, x: start.rect.x + start.rect.w / 2, y: start.rect.y - D.startGap / 2, pool: start.pool, before: start.id });
  const firstPool = pools[0];
  const anchor = start?.rect ?? (firstPool ? { x: firstPool.rect.x + firstPool.rect.w / 2 - D.nodeW / 2, y: rowTop(0), w: D.nodeW, h: D.nodeH } : null);
  let startPlace: StartPlace | null = null;
  if (anchor) {
    const cx = anchor.x + anchor.w / 2;
    const rect = { x: cx - D.startW / 2, y: rowTop(0) - D.startGap - D.startH, w: D.startW, h: D.startH };
    const [from, to] = [swap({ x: cx, y: bottom(rect) }), swap({ x: cx, y: start?.rect.y ?? 0 })];
    startPlace = { rect, wire: start ? `M ${from.x} ${from.y} L ${to.x} ${to.y}` : null };
  }
  // ---- „zmień tor”: w innych poolach agentów, na wysokości kroku — przeniesienie bez zmiany kolejności
  const kindOf = new Map(spec.steps.map((s) => [s.id, s.kind]));
  const systemPools = new Set(spec.pools.filter((p) => p.system).map((p) => p.id));
  for (const [id, place] of steps) {
    const kind = kindOf.get(id);
    if (isFolded(place.pool)) continue;
    if (!kind || kind === "wait" || kind === "review" || kind === "subprocess" || kind === "object_save" || kind === "object_read" || kind === "service_call" || kind === "script" || kind === "publish" || kind === "loop" || kind === "loop_end" || kind === "fork" || kind === "join") continue;
    for (const pool of pools) {
      // zadanie manualne wraca też do poola systemowego (bez asystenta)
      if (pool.id === place.pool || (systemPools.has(pool.id) && kind !== "manual") || pool.folded) continue;
      const busy = pool.stepIds.some((sid) => steps.get(sid)?.rank === place.rank);
      const x = busy ? pool.rect.x + D.poolPadX / 2 : pool.rect.x + pool.rect.w / 2;
      points.push({ key: `lane:${id}:${pool.id}`, x, y: place.rect.y + place.rect.h / 2, pool: pool.id, move: id });
    }
  }
  for (const pool of pools) {
    if (pool.stepIds.length || pool.folded) continue;
    points.push({ key: `pool:${pool.id}`, x: pool.rect.x + pool.rect.w / 2, y: rowTop(0) + D.nodeH / 2, pool: pool.id });
  }

  // ---- pasy pętli: od górnej krawędzi „Pętli” do dolnej krawędzi jej końca, przez wszystkie poole
  const pairs = loopPairs(spec);
  const bodies = new Map(pairs.map((p) => [p.loop.id, loopBody(spec, p.loop.id)]));
  const loops: LoopPlace[] = [];
  const left = (pools[0]?.rect.x ?? D.margin) - D.loopPad;
  const rightEdge = (pools.at(-1) ? right((pools.at(-1) as PoolPlace).rect) : width - D.margin) + D.loopPad;
  for (const { loop, end } of pairs) {
    const a = steps.get(loop.id);
    const b = steps.get(end.id);
    if (!a || !b) continue;
    const depth = pairs.filter((o) => o.loop.id !== loop.id && bodies.get(o.loop.id)?.has(loop.id)).length;
    const inset = depth * D.loopInset;
    const top = a.rect.y - D.loopPad + inset / 2;
    const low = bottom(b.rect) + D.loopPad - inset / 2;
    loops.push({ id: loop.id, endId: end.id, depth, folded: foldedLoops.has(loop.id), rect: { x: left + inset, y: top, w: rightEdge - left - 2 * inset, h: low - top } });
  }

  const placed: LinePlace[] = lines.map((l) => ({
    id: l.id,
    y: lineY(l.id),
    x1: (pools[0]?.rect.x ?? D.margin) - 20,
    x2: (pools.at(-1) ? right((pools.at(-1) as PoolPlace).rect) : width - D.margin) + 20,
    crossings: [...new Set(crossed.get(l.id))].sort((a, b) => a - b),
  }));

  const size = { w: Math.max(width, D.margin * 2), h: totalH };
  return {
    start: startPlace && { ...startPlace, rect: turn(startPlace.rect) },
    lines: placed,
    loops: loops.map((l) => ({ ...l, rect: turn(l.rect) })),
    steps: new Map([...steps].map(([id, s]) => [id, { ...s, rect: turn(s.rect) }])),
    pools: pools.map((p) => ({ ...p, rect: turn(p.rect) })),
    routes: routes.map((r) => ({ ...r, label: r.label && swap(r.label) })),
    points: points.map((p) => ({ ...p, ...swap(p) })),
    width: horizontal ? size.h : size.w,
    height: horizontal ? size.w : size.h,
    horizontal,
  };
}

/** Czy dwa prostokąty się nakładają — testy układu. */
export function overlaps(a: Rect, b: Rect, gap = 0): boolean {
  return a.x < right(b) + gap && right(a) + gap > b.x && a.y < bottom(b) + gap && bottom(a) + gap > b.y;
}
