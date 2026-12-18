// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Pętla na schemacie: para kroków „Pętla” i „Koniec pętli” z krokami powtarzanymi pomiędzy (dowolne poole).
 * Zwinięcie to tylko widok (definicja bez zmian): kroki ze środka znikają, a początek prowadzi wprost do końca.
 */
import type { Edge, ProcessSpec, Step } from "./processApi";

/** Para kroków pętli obecnych w definicji. */
export interface LoopPair {
  loop: Step;
  end: Step;
}

export function loopPairs(spec: ProcessSpec): LoopPair[] {
  const out: LoopPair[] = [];
  for (const loop of spec.steps) {
    if (loop.kind !== "loop") continue;
    const end = spec.steps.find((s) => s.kind === "loop_end" && s.loop_of === loop.id);
    if (end) out.push({ loop, end });
  }
  return out;
}

/** Kroki w środku pętli: osiągalne z jej początku drogami dalej i do poprawki, bez wejścia za jej koniec. */
export function loopBody(spec: ProcessSpec, loopId: string): Set<string> {
  const end = spec.steps.find((s) => s.kind === "loop_end" && s.loop_of === loopId)?.id;
  const succ = new Map<string, string[]>();
  for (const e of spec.edges) if (e.kind !== "error") succ.set(e.source, [...(succ.get(e.source) ?? []), e.target]);
  const seen = new Set<string>();
  const stack = [...(succ.get(loopId) ?? [])];
  while (stack.length) {
    const id = stack.pop() as string;
    if (seen.has(id) || id === loopId || id === end) continue;
    seen.add(id);
    stack.push(...(succ.get(id) ?? []));
  }
  return seen;
}

/** Przewód widoku zwiniętej pętli: początek → koniec (nie ma go w definicji, więc bez „+” i usuwania). */
export const FOLD_EDGE = "fold__";
export const isFoldEdge = (id: string) => id.startsWith(FOLD_EDGE);

/** Definicja do rysowania: zwinięte pętle bez kroków ze środka, początek prowadzi wprost do końca. */
export function foldLoops(spec: ProcessSpec, folded: ReadonlySet<string>): ProcessSpec {
  const pairs = loopPairs(spec).filter((p) => folded.has(p.loop.id));
  if (!pairs.length) return spec;
  const hidden = new Set<string>();
  for (const p of pairs) for (const id of loopBody(spec, p.loop.id)) hidden.add(id);
  const edges: Edge[] = spec.edges.filter((e) => !hidden.has(e.source) && !hidden.has(e.target));
  for (const p of pairs) {
    if (hidden.has(p.loop.id)) continue; // pętla w środku innej zwiniętej
    edges.push({ id: `${FOLD_EDGE}${p.loop.id}`, source: p.loop.id, target: p.end.id, kind: "next", condition: "" });
  }
  return { ...spec, steps: spec.steps.filter((s) => !hidden.has(s.id)), edges };
}

/** Liczba kroków w środku każdej pętli (do opisu zwiniętej pętli). */
export function loopSizes(spec: ProcessSpec): Map<string, number> {
  return new Map(loopPairs(spec).map((p) => [p.loop.id, loopBody(spec, p.loop.id).size]));
}
