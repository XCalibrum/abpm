// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Punkt kontrolny jako linia pozioma: definicja zapisuje kroki tuż nad linią (`after`), „nad linią” to one i ich
 * poprzednicy, a linia przecina każde przejście „dalej” z kroku nad nią do kroku pod nią. Te same reguły co w
 * `backend/modules/processes/checkpoints.py`.
 */
import type { Checkpoint, Edge, ProcessSpec } from "./processApi";

const nextEdges = (spec: ProcessSpec) => spec.edges.filter((e) => e.kind === "next");

export function above(spec: ProcessSpec, point: Pick<Checkpoint, "after">): Set<string> {
  const before = new Map<string, string[]>();
  for (const e of nextEdges(spec)) before.set(e.target, [...(before.get(e.target) ?? []), e.source]);
  const known = new Set(spec.steps.map((s) => s.id));
  const seen = new Set<string>();
  const stack = point.after.filter((x) => known.has(x));
  while (stack.length) {
    const step = stack.pop() as string;
    if (seen.has(step)) continue;
    seen.add(step);
    stack.push(...(before.get(step) ?? []).filter((x) => known.has(x)));
  }
  return seen;
}

export function cut(spec: ProcessSpec, point: Pick<Checkpoint, "after">): Edge[] {
  const over = above(spec, point);
  return nextEdges(spec).filter((e) => over.has(e.source) && !over.has(e.target));
}

/** Zbiór kroków nad linią zapisany krótko: tylko te, z których wychodzi przecięte przejście. */
export const frontier = (spec: ProcessSpec, over: ReadonlySet<string>): string[] => [
  ...new Set(nextEdges(spec).filter((e) => over.has(e.source) && !over.has(e.target)).map((e) => e.source)),
];

export interface LinePosition {
  y: number;
  after: string[];
}

/**
 * Miejsca, w których może stanąć linia `moving` (`null`: nowa): granice między rzędami kroków na bieżącym układzie.
 * Pomija miejsca bez żadnego przejścia i zajęte przez inne punkty.
 */
export function linePositions(spec: ProcessSpec, rects: ReadonlyMap<string, { rect: { y: number; h: number } }>, moving: string | null): LinePosition[] {
  const rows = [...new Set([...rects.values()].map((p) => p.rect.y))].sort((a, b) => a - b);
  const taken = new Set(
    (spec.checkpoints ?? []).filter((c) => c.id !== moving).map((c) => cut(spec, c).map((e) => e.id).sort().join()),
  );
  const seen = new Set<string>();
  const out: LinePosition[] = [];
  for (let i = 1; i < rows.length; i += 1) {
    const boundary = rows[i] as number;
    const over = new Set([...rects].filter(([, p]) => p.rect.y < boundary).map(([id]) => id));
    const after = frontier(spec, over);
    const key = cut(spec, { after }).map((e) => e.id).sort().join();
    if (!key || taken.has(key) || seen.has(key)) continue;
    seen.add(key);
    const low = Math.max(...[...rects.values()].filter((p) => p.rect.y < boundary).map((p) => p.rect.y + p.rect.h));
    out.push({ y: boundary - Math.min(30, (boundary - low) / 2), after });
  }
  return out;
}

export const nearest = (positions: readonly LinePosition[], y: number): number =>
  positions.reduce((best, p, i) => (Math.abs(p.y - y) < Math.abs((positions[best] as LinePosition).y - y) ? i : best), 0);

/** Kroki znikają z definicji: linie opierają się na krokach, które do nich prowadziły. */
export function liftLines(before: ProcessSpec, after: ProcessSpec): ProcessSpec {
  if (!after.checkpoints?.length) return after;
  const kept = new Set(after.steps.map((s) => s.id));
  const incoming = new Map<string, string[]>();
  for (const e of nextEdges(before)) incoming.set(e.target, [...(incoming.get(e.target) ?? []), e.source]);
  const up = (step: string, seen: Set<string>): string[] => {
    if (kept.has(step)) return [step];
    if (seen.has(step)) return [];
    seen.add(step);
    return (incoming.get(step) ?? []).flatMap((x) => up(x, seen));
  };
  return { ...after, checkpoints: after.checkpoints.map((c) => ({ ...c, after: [...new Set(c.after.flatMap((s) => up(s, new Set())))] })) };
}

/** Stan linii w podglądzie przebiegu. */
export type LineState = "ahead" | "waiting" | "checking" | "human" | "passed" | "corrected" | "rejected" | "failed";
