// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * „Połącz” stawia system, nie użytkownik: po każdej zmianie strzałek stoi tam, gdzie gałęzie bramki równoległej
 * (`fork`) znów się schodzą. Przełączenie bramki między „jedną drogą” a „wszystkimi naraz” dokłada je lub usuwa.
 */
import { forkBody, joinOf } from "./forks";
import { newId, nextOf, SYSTEM_POOL, tidySystemPool, type Edge, type ProcessSpec, type Step } from "./processApi";

/** Bez powtórzonych przejść, kolejność (a więc kolejność gałęzi) zostaje. */
function unique(edges: Edge[]): Edge[] {
  const seen = new Set<string>();
  return edges.filter((e) => {
    const key = `${e.source}>${e.target}:${e.kind}`;
    if (e.source === e.target || seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}

/** Przestawia „Połącz” rozgałęzienia na pierwszy wspólny krok wszystkich jego gałęzi. */
function placeJoin(spec: ProcessSpec, forkId: string, joinId: string): ProcessSpec {
  const after = nextOf(spec, joinId)[0]?.target;
  // graf tak, jakby „Połącz” nie było
  const resolve = (id: string) => (id === joinId ? after : id);
  const succ = (id: string) => nextOf(spec, id).map((e) => resolve(e.target));
  const starts = succ(forkId).filter((id): id is string => !!id);
  if (starts.length < 2) return spec;

  const distances = starts.map((start) => {
    const seen = new Map([[start, 0]]);
    for (const [id, d] of seen) {
      for (const next of succ(id)) if (next && next !== forkId && !seen.has(next)) seen.set(next, d + 1);
    }
    return seen;
  });
  const farthest = (id: string) => Math.max(...distances.map((d) => d.get(id)!));
  const merge = [...distances[0]!.keys()].filter((id) => distances.every((d) => d.has(id))).sort((a, b) => farthest(a) - farthest(b))[0];
  // gałęzie się nie schodzą, a „Połącz” ma ciąg dalszy: zostaje, gdzie było (serwer pokaże uwagę)
  if (!merge && after) return spec;

  const body = new Set<string>();
  const queue = [...starts];
  while (queue.length) {
    const id = queue.shift()!;
    if (id === merge || id === forkId || body.has(id)) continue;
    body.add(id);
    queue.push(...succ(id).filter((x): x is string => !!x));
  }

  const edges: Edge[] = [];
  for (const e of spec.edges) {
    if (e.kind !== "next") edges.push(e);
    else if (e.source !== joinId) {
      const target = resolve(e.target);
      const inside = e.source === forkId || body.has(e.source);
      if (inside && (target === merge || !target)) edges.push({ ...e, target: joinId });
      else if (target) edges.push({ ...e, target });
    }
  }
  const link = (source: string, target: string) => edges.push({ id: newId("e", [...spec.edges, ...edges].map((e) => e.id)), source, target, kind: "next", condition: "" });
  if (merge) link(joinId, merge);
  else {
    for (const s of spec.steps) if (body.has(s.id) && s.kind !== "end" && nextOf(spec, s.id).length === 0) link(s.id, joinId);
  }
  return { ...spec, edges: unique(edges) };
}

/** Po zmianie z kanwy (`prev` → `next`): „Połącz” każdej bramki równoległej wraca na miejsce zejścia jej gałęzi. */
export function syncJoins(prev: ProcessSpec, next: ProcessSpec): ProcessSpec {
  // najpierw zagnieżdżone (mniejsze), bo zewnętrzne przechodzą przez nie
  const forks = next.steps
    .filter((s) => s.kind === "fork")
    .map((s) => ({ id: s.id, size: forkBody(prev, s.id).length }))
    .sort((a, b) => a.size - b.size);
  return forks.reduce((spec, { id }) => {
    const join = joinOf(prev, id)?.id;
    return join && spec.steps.some((s) => s.id === join) ? placeJoin(spec, id, join) : spec;
  }, next);
}

/** Bramka: `parallel` = wszystkie drogi naraz (`fork` z „Połącz”), inaczej jedna droga wg warunku (`gate`). */
export function setParallel(spec: ProcessSpec, stepId: string, parallel: boolean, joinTitle = "Połącz"): ProcessSpec {
  const step = spec.steps.find((s) => s.id === stepId);
  if (!step || step.kind !== (parallel ? "gate" : "fork")) return spec;
  const steps = spec.steps.map((s): Step => (s.id === stepId ? { ...s, kind: parallel ? "fork" : "gate" } : s));

  if (!parallel) {
    const join = joinOf(spec, stepId)?.id;
    if (!join) return { ...spec, steps };
    const after = nextOf(spec, join)[0]?.target;
    const edges = spec.edges.flatMap((e) => {
      if (e.source === join) return [];
      if (e.target !== join) return [e];
      return after ? [{ ...e, target: after }] : [];
    });
    return tidySystemPool({ ...spec, steps: steps.filter((s) => s.id !== join), edges: unique(edges) });
  }

  const joinId = newId("s", spec.steps.map((s) => s.id));
  const join: Step = { id: joinId, pool: SYSTEM_POOL, kind: "join", title: joinTitle, instructions: "", max_rounds: 3 };
  // warunki należą do bramki z jedną drogą
  let edges: Edge[] = spec.edges.map((e) => (e.source === stepId && e.kind === "next" ? { id: e.id, source: e.source, target: e.target, kind: e.kind, condition: "" } : e));
  const out = edges.filter((e) => e.source === stepId && e.kind === "next");
  const id = () => newId("e", edges.map((e) => e.id));
  if (out.length === 0) edges = [...edges, { id: id(), source: stepId, target: joinId, kind: "next", condition: "" }];
  if (out.length === 1) {
    edges = edges.map((e) => (e === out[0] ? { ...e, target: joinId } : e));
    edges = [...edges, { id: id(), source: joinId, target: out[0]!.target, kind: "next", condition: "" }];
  }
  const made = tidySystemPool({ ...spec, steps: [...steps, join], edges });
  return out.length > 1 ? placeJoin(made, stepId, joinId) : made;
}
