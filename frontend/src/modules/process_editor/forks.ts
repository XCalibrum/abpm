// SPDX-License-Identifier: LicenseRef-ABPM
/** Pary „Rozdziel” i „Połącz” wyliczane z grafu (odpowiednik `processes/forks.py` na potrzeby edytora). */
import type { ProcessSpec, Step } from "./processApi";

const nextTargets = (spec: ProcessSpec, id: string) => spec.edges.filter((e) => e.source === id && e.kind === "next").map((e) => e.target);

/** „Połącz” zamykające rozgałęzienie: pierwsze na drogach „dalej” z jego gałęzi (zagnieżdżone pary się znoszą). */
export function joinOf(spec: ProcessSpec, forkId: string): Step | undefined {
  const byId = new Map(spec.steps.map((s) => [s.id, s]));
  const queue: [string, number][] = nextTargets(spec, forkId).map((id) => [id, 0]);
  const seen = new Set<string>();
  while (queue.length) {
    const [id, depth] = queue.shift()!;
    const step = byId.get(id);
    if (!step || id === forkId || seen.has(`${id}:${depth}`) || depth > spec.steps.length) continue;
    seen.add(`${id}:${depth}`);
    if (step.kind === "join" && depth === 0) return step;
    const inner = step.kind === "fork" ? depth + 1 : step.kind === "join" ? depth - 1 : depth;
    queue.push(...nextTargets(spec, id).map((t): [string, number] => [t, inner]));
  }
  return undefined;
}

/** Kroki wszystkich gałęzi rozgałęzienia (bez samego „Połącz”). */
export function forkBody(spec: ProcessSpec, forkId: string): Step[] {
  const join = joinOf(spec, forkId)?.id;
  const seen = new Set<string>();
  const queue = nextTargets(spec, forkId);
  while (queue.length) {
    const id = queue.shift()!;
    if (id === join || id === forkId || seen.has(id)) continue;
    seen.add(id);
    queue.push(...spec.edges.filter((e) => e.source === id).map((e) => e.target));
  }
  return spec.steps.filter((s) => seen.has(s.id));
}

/** Kroki z efektem, którego transakcja nie cofnie. */
export const externalEffects = (spec: ProcessSpec, forkId: string) => forkBody(spec, forkId).filter((s) => s.kind === "service_call" || s.kind === "publish");
