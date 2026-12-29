// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Oś czasu przebiegu: czas rzeczywisty na jednostki osi (długie czekanie skrócone, ale nadal widoczne).
 * Bez Reacta, żeby dało się to sprawdzić testami.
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
