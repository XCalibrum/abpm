// SPDX-License-Identifier: LicenseRef-ABPM
import { predecessors } from "./muting";
import type { ProcessSpec } from "./processApi";

/** Kroki osiągalne w przód z podanych korzeni (po wszystkich przewodach). */
function forward(spec: ProcessSpec, roots: string[]): Set<string> {
  const out = new Map<string, string[]>();
  for (const e of spec.edges) out.set(e.source, [...(out.get(e.source) ?? []), e.target]);
  const seen = new Set<string>();
  const stack = [...roots];
  while (stack.length) {
    const id = stack.pop()!;
    if (seen.has(id)) continue;
    seen.add(id);
    stack.push(...(out.get(id) ?? []));
  }
  return seen;
}

/**
 * Kroki, z których `stepId` może brać wartości: leżą na jakiejś drodze od startu (albo od wejścia ścieżki błędu)
 * do tego kroku. Krok za blokiem i gałąź, która do niego nie prowadzi, odpadają. Krok ścieżki błędu widzi też
 * cały główny przebieg, bo błąd mógł paść wszędzie. Tak samo liczy serwer (`reachable_before` w A14).
 */
export function reachableBefore(spec: ProcessSpec, stepId: string): Set<string> {
  const ids = new Set(spec.steps.map((s) => s.id));
  if (!spec.start || !ids.has(spec.start)) return new Set();
  const flowIn = new Set(spec.edges.filter((e) => e.kind !== "error").map((e) => e.target));
  const errorPools = new Set(spec.pools.filter((p) => p.error).map((p) => p.id));
  const entries = spec.steps.filter((s) => errorPools.has(s.pool) && !flowIn.has(s.id)).map((s) => s.id);
  const live = forward(spec, [spec.start, ...entries]);
  const allowed = new Set([...predecessors(spec, stepId)].filter((id) => live.has(id)));
  const own = spec.steps.find((s) => s.id === stepId);
  if (own && errorPools.has(own.pool)) for (const id of forward(spec, [spec.start])) allowed.add(id);
  allowed.delete(stepId);
  return allowed;
}

/** Schemat do wyboru źródła: tylko kroki osiągalne przed blokiem i sam blok, przewody między nimi, pule z krokami. */
export function pickSpec(spec: ProcessSpec, stepId: string, keep: ReadonlySet<string>): ProcessSpec {
  const steps = spec.steps.filter((s) => s.id === stepId || keep.has(s.id));
  const ids = new Set(steps.map((s) => s.id));
  const pools = new Set(steps.map((s) => s.pool));
  return {
    ...spec,
    pools: spec.pools.filter((p) => pools.has(p.id)),
    steps,
    edges: spec.edges.filter((e) => ids.has(e.source) && ids.has(e.target)),
    start: spec.start && ids.has(spec.start) ? spec.start : null,
  };
}
