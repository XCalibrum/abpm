// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Układ automatyczny diagramu przejść: wartości w warstwach od startowych, bez liczenia powrotów.
 * Strzałka przez kilka warstw rezerwuje w nich wolne miejsce, żeby nie biegła pod kafelkiem.
 */
import type { Transitions } from "./ObjectsPage";

type Point = { x: number; y: number };

export const STEP = { x: 220, y: 110 };

export function arrange(keys: string[], flow: Transitions, horizontal: boolean): Record<string, Point> {
  const known = new Set(keys);
  const edges = flow.edges.filter((e) => known.has(e.source) && known.has(e.target));
  const linked = new Set(edges.flatMap((e) => [e.source, e.target]));
  const targets = new Set(edges.map((e) => e.target));

  // przejście w głąb od startowych: strzałka wracająca na ścieżkę liczy się odwrócona
  const seen = new Map<string, "open" | "done">();
  const order: string[] = [];
  const forward: [string, string][] = [];
  // para w obie strony to jedno miejsce w układzie
  const link = (from: string, to: string) => {
    if (!forward.some(([a, b]) => a === from && b === to)) forward.push([from, to]);
  };
  const walk = (key: string) => {
    seen.set(key, "open");
    for (const e of edges) {
      if (e.source !== key) continue;
      if (seen.get(e.target) === "open") {
        link(e.target, key);
        continue;
      }
      link(key, e.target);
      if (!seen.has(e.target)) walk(e.target);
    }
    seen.set(key, "done");
    order.unshift(key);
  };
  const roots = [...keys.filter((k) => flow.start.includes(k)), ...keys.filter((k) => !targets.has(k)), ...keys];
  for (const key of roots) if (linked.has(key) && !seen.has(key)) walk(key);

  const rank = new Map<string, number>(order.map((k) => [k, 0]));
  for (const key of order) for (const [from, to] of forward) if (from === key) rank.set(to, Math.max(rank.get(to)!, rank.get(from)! + 1));

  const layers: string[][] = [];
  const parents = new Map<string, string[]>();
  const put = (id: string, at: number) => (layers[at] ??= []).push(id);
  for (const key of order) put(key, rank.get(key)!);
  forward.forEach(([from, to], i) => {
    let previous = from;
    for (let at = rank.get(from)! + 1; at < rank.get(to)!; at++) {
      const gap = ` ${i} ${at}`;
      put(gap, at);
      parents.set(gap, [previous]);
      previous = gap;
    }
    parents.set(to, [...(parents.get(to) ?? []), previous]);
  });

  // w warstwie bliżej swoich poprzedników
  for (let at = 1; at < layers.length; at++) {
    const above = layers[at - 1]!;
    const middle = (id: string) => {
      const from = (parents.get(id) ?? []).map((p) => above.indexOf(p) - (above.length - 1) / 2);
      return from.length ? from.reduce((a, b) => a + b, 0) / from.length : 0;
    };
    layers[at]!.sort((a, b) => middle(a) - middle(b));
  }
  const loose = keys.filter((k) => !linked.has(k));
  if (loose.length) layers.push(loose);

  const across = horizontal ? STEP.y : STEP.x;
  const along = horizontal ? STEP.x : STEP.y;
  const widest = Math.max(0, ...layers.map((l) => l.length));
  const out: Record<string, Point> = {};
  layers.forEach((layer, depth) =>
    layer.forEach((id, i) => {
      if (!known.has(id)) return;
      const side = Math.round((i + (widest - layer.length) / 2) * across);
      out[id] = horizontal ? { x: depth * along, y: side } : { x: side, y: depth * along };
    }),
  );
  return out;
}
