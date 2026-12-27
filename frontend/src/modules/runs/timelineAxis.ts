// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Oś czasu przebiegu: czas rzeczywisty na jednostki osi (długie czekanie skrócone, ale nadal widoczne),
 * tory równoległych gałęzi i stan przebiegu w wybranej chwili. Bez Reacta, żeby dało się to sprawdzić testami.
 */

export interface Span {
  start: number;
  /** koniec kroku, dla trwającego: koniec osi */
  end: number;
}

export interface Axis {
  /** długość osi w jednostkach (nie w milisekundach, bo czekanie jest skrócone) */
  total: number;
  toUnit: (time: number) => number;
  toTime: (unit: number) => number;
  /** odcinki wyraźnie skrócone: podpisuje się na nich prawdziwy czas */
  breaks: { from: number; to: number; ms: number }[];
}

const quantile = (sorted: number[], q: number) => sorted[Math.min(sorted.length - 1, Math.floor(sorted.length * q))] ?? 0;

/**
 * Odcinek między kolejnymi początkami i końcami kroków ma szerokość równą czasowi, dopóki nie przekracza
 * dwóch typowych kroków. Dłuższy rośnie już tylko logarytmicznie, a bardzo krótki dostaje minimum.
 */
export function buildAxis(spans: Span[], start: number, end: number): Axis {
  const marks = [...new Set([start, end, ...spans.flatMap((s) => [s.start, s.end])])].filter((t) => t >= start && t <= end).sort((a, b) => a - b);
  const durations = spans.map((s) => s.end - s.start).filter((d) => d > 0).sort((a, b) => a - b);
  const typical = Math.max(1000, quantile(durations, 0.6));
  const limit = typical * 2;
  const least = typical * 0.12;
  const units = [0];
  const breaks: Axis["breaks"] = [];
  for (let i = 1; i < marks.length; i++) {
    const ms = marks[i]! - marks[i - 1]!;
    const width = ms <= limit ? Math.max(least, ms) : limit + typical * 0.2 * Math.log2(ms / limit);
    const from = units[i - 1]!;
    units.push(from + width);
    if (ms > typical * 6) breaks.push({ from, to: from + width, ms });
  }
  const total = units[units.length - 1] || 1;
  const map = (value: number, xs: number[], ys: number[]) => {
    if (xs.length < 2 || value <= xs[0]!) return ys[0]!;
    if (value >= xs[xs.length - 1]!) return ys[ys.length - 1]!;
    let lo = 0;
    let hi = xs.length - 1;
    while (hi - lo > 1) {
      const mid = (lo + hi) >> 1;
      if (xs[mid]! <= value) lo = mid;
      else hi = mid;
    }
    return ys[lo]! + ((value - xs[lo]!) / (xs[hi]! - xs[lo]!)) * (ys[hi]! - ys[lo]!);
  };
  return { total, breaks, toUnit: (t) => map(t, marks, units), toTime: (u) => map(u, units, marks) };
}

/** Tor puli systemowej (Rozdziel, Połącz, Koniec…), osobny od agentów i gałęzi. */
export const SYSTEM_LANE = "@system";

export interface Lane {
  /** nazwa gałęzi, `""` = sam przebieg, `SYSTEM_LANE` = pula systemowa */
  name: string;
  /** ile wierszy potrzeba, gdy kroki jednego toru nachodzą na siebie */
  rows: number;
  items: { index: number; row: number }[];
}

/** Tor na przebieg, na pulę systemową i na każdą gałąź (po nazwie, więc pętla z bramką nie mnoży torów). Kroki w kolejności startu. */
export function buildLanes(events: (Span & { branch: string; system?: boolean })[]): Lane[] {
  const lanes = new Map<string, Lane & { ends: number[] }>();
  if (events.some((e) => !e.branch && !e.system)) lanes.set("", { name: "", rows: 1, items: [], ends: [] });
  events.forEach((e, index) => {
    const name = e.system ? SYSTEM_LANE : e.branch;
    let lane = lanes.get(name);
    if (!lane) lanes.set(name, (lane = { name, rows: 1, items: [], ends: [] }));
    let row = lane.ends.findIndex((end) => end <= e.start);
    if (row < 0) row = lane.ends.length;
    lane.ends[row] = e.end;
    lane.rows = Math.max(lane.rows, lane.ends.length);
    lane.items.push({ index, row });
  });
  return [...lanes.values()].map(({ name, rows, items }) => ({ name, rows, items }));
}

/**
 * Długość widocznego okna osi w jednostkach: tyle, żeby typowy krok miał co najmniej `minPx` pikseli.
 * `total` = cały przebieg mieści się na ekranie.
 */
export function windowSize(axis: Axis, spans: Span[], width: number, minPx: number): number {
  if (spans.length <= 24 || width <= 0) return axis.total;
  const widths = spans.map((s) => axis.toUnit(s.end) - axis.toUnit(s.start)).filter((w) => w > 0).sort((a, b) => a - b);
  const median = quantile(widths, 0.5);
  const size = median > 0 ? (width / minPx) * median : axis.total;
  return size < axis.total * 0.85 ? size : axis.total;
}
