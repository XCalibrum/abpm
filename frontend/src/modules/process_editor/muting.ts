// SPDX-License-Identifier: LicenseRef-ABPM
import type { Edge, ProcessSpec } from "./processApi";

/**
 * Wygaszanie ścieżek na kanwie (stan widokowy, nie część definicji).
 * Korzenie = przewody kliknięte przez użytkownika. Z nich wynika, co jest przygaszone:
 * - krok jest wygaszony, gdy każdy przewód do niego wchodzący jest korzeniem albo wychodzi z kroku wygaszonego
 *   (krok startowy nigdy, krok bez wejść nigdy),
 * - przewód jest wygaszony, gdy jest korzeniem albo jego źródło jest wygaszone.
 * Liczone jako największy zbiór kroków osiągalnych od korzeni, który spełnia tę regułę. Dzięki temu pętla
 * (zwrot do poprawki) leżąca w całości na wygaszonej ścieżce też gaśnie, a krok, do którego wchodzi jeszcze
 * widoczny przewód (scalenie), zostaje widoczny i ścieżka kończy się przed nim. Wynik nie zależy od kolejności klików.
 */
export interface Muted {
  edges: Set<string>;
  steps: Set<string>;
}

export const NOTHING_MUTED: Muted = { edges: new Set(), steps: new Set() };

function incomingBy(spec: ProcessSpec): Map<string, Edge[]> {
  const m = new Map<string, Edge[]>();
  for (const e of spec.edges) m.set(e.target, [...(m.get(e.target) ?? []), e]);
  return m;
}

export function computeMuted(spec: ProcessSpec, roots: Iterable<string>): Muted {
  const rootSet = new Set(roots);
  const live = spec.edges.filter((e) => rootSet.has(e.id));
  if (!live.length) return NOTHING_MUTED;
  const stepIds = new Set(spec.steps.map((s) => s.id));
  const outgoing = new Map<string, Edge[]>();
  for (const e of spec.edges) outgoing.set(e.source, [...(outgoing.get(e.source) ?? []), e]);
  const incoming = incomingBy(spec);

  // kandydaci: wszystko osiągalne w przód od celów korzeni
  const steps = new Set<string>();
  const stack = live.map((e) => e.target);
  while (stack.length) {
    const id = stack.pop()!;
    if (steps.has(id) || !stepIds.has(id) || id === spec.start) continue;
    steps.add(id);
    for (const e of outgoing.get(id) ?? []) stack.push(e.target);
  }
  // odrzucaj kroki z widocznym wejściem, aż nic się nie zmieni (największy punkt stały)
  let changed = true;
  while (changed) {
    changed = false;
    for (const id of steps) {
      const ins = incoming.get(id) ?? [];
      if (!ins.length || ins.some((e) => !rootSet.has(e.id) && !steps.has(e.source))) {
        steps.delete(id);
        changed = true;
      }
    }
  }
  const edges = new Set(spec.edges.filter((e) => rootSet.has(e.id) || steps.has(e.source)).map((e) => e.id));
  return { edges, steps };
}

/**
 * „Pokaż” na przewodzie: usuwa korzenie, z których wynika jego wygaszenie (przeszukiwanie wstecz po
 * wygaszonych przewodach), żeby jedno kliknięcie zawsze odsłaniało przewód, który użytkownik widzi jako wygaszony.
 */
export function unmuteRoots(spec: ProcessSpec, roots: string[], edgeId: string): string[] {
  const muted = computeMuted(spec, roots);
  const byId = new Map(spec.edges.map((e) => [e.id, e]));
  const incoming = incomingBy(spec);
  const drop = new Set<string>();
  const seen = new Set<string>();
  const stack = [edgeId];
  while (stack.length) {
    const id = stack.pop()!;
    if (seen.has(id)) continue;
    seen.add(id);
    if (roots.includes(id)) drop.add(id);
    const e = byId.get(id);
    if (!e || !muted.steps.has(e.source)) continue;
    for (const inc of incoming.get(e.source) ?? []) if (muted.edges.has(inc.id)) stack.push(inc.id);
  }
  return roots.filter((r) => !drop.has(r) && r !== edgeId);
}

/** Odrzuca zapisane korzenie, których przewodów nie ma już w definicji. */
export function pruneRoots(spec: ProcessSpec, roots: string[]): string[] {
  const ids = new Set(spec.edges.map((e) => e.id));
  return roots.filter((r) => ids.has(r));
}

/**
 * Kroki, które poprzedzają `stepId` na jakiejkolwiek ścieżce (wstecz po wszystkich przewodach, także pętle
 * i drogi błędu). Tylko z nich krok może brać wartości. Sam krok nie jest swoim poprzednikiem.
 */
export function predecessors(spec: ProcessSpec, stepId: string): Set<string> {
  const incoming = incomingBy(spec);
  const out = new Set<string>();
  const stack = (incoming.get(stepId) ?? []).map((e) => e.source);
  while (stack.length) {
    const id = stack.pop()!;
    if (out.has(id) || id === stepId) continue;
    out.add(id);
    for (const e of incoming.get(id) ?? []) stack.push(e.source);
  }
  return out;
}

/** Korzenie dla „Przygaś ścieżki błędów”: przewody błędu i zwroty do poprawki. */
export const errorRoots = (spec: ProcessSpec): string[] => spec.edges.filter((e) => e.kind === "error" || e.kind === "rework").map((e) => e.id);
