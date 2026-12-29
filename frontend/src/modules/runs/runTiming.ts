// SPDX-License-Identifier: LicenseRef-ABPM
import type { CanvasTiming } from "@/modules/process_editor/canvasTiming";
import type { ProcessSpec } from "@/modules/process_editor/processApi";
import type { TimelineEvent } from "./RunPlayer";
import type { Bar } from "./RunTimeline";

/** krótsza przerwa to zwykłe przejście silnika, nie czekanie */
const MIN_GAP = 1000;
/** dokładność jak w podpisie, żeby schemat nie przeliczał się co klatkę */
const rounded = (ms: number) => (ms < 60_000 ? Math.round(ms / 100) * 100 : Math.round(ms / 1000) * 1000);

/**
 * Czasy kroków i przerw w chwili `time` (kroki jeszcze niezaczęte nie mają czasu) oraz modele pul z całego przebiegu.
 * `bars[i]` to przedział zdarzenia `events[i]`.
 */
export function runTiming(spec: ProcessSpec | undefined, events: TimelineEvent[], bars: Bar[], time: number): Omit<CanvasTiming, "format" | "waited"> {
  const poolOf = new Map((spec?.steps ?? []).map((s) => [s.id, s.pool]));
  const steps: CanvasTiming["steps"] = {};
  const pools: CanvasTiming["pools"] = {};
  const runs = new Map<string, number[]>();
  events.forEach((e, i) => {
    const model = e.model || e.runtime;
    const pool = poolOf.get(e.step_id);
    if (model && pool && !pools[pool]?.includes(model)) pools[pool] = [...(pools[pool] ?? []), model];
    // punkt kontrolny to linia, nie karta kroku
    if (e.kind === "checkpoint") return;
    runs.set(e.run_id ?? "", [...(runs.get(e.run_id ?? "") ?? []), i]);
    const bar = bars[i]!;
    // „Koniec” i „Połącz” nie pracują, więc ich „0 ms” nic nie mówi
    if (bar.start > time || e.kind === "end" || e.kind === "join") return;
    const step = (steps[e.step_id] ??= { ms: 0, rounds: 0, waiting: false, human: false, container: e.kind === "fork" || e.kind === "loop" });
    step.ms += Math.max(0, Math.min(bar.end, time) - bar.start);
    step.rounds += 1;
    step.waiting ||= e.status === "waiting" && !step.container && (bar.end > time || !e.finished_at);
    step.human ||= bar.human && !step.container;
  });
  const edges: CanvasTiming["edges"] = {};
  for (const list of runs.values()) {
    list.sort((a, b) => events[a]!.seq - events[b]!.seq);
    list.forEach((i, k) => {
      const next = list[k + 1];
      const edge = events[i]!.edge;
      if (next === undefined || !edge || !events[i]!.finished_at || bars[next]!.start > time) return;
      const gap = bars[next]!.start - bars[i]!.end;
      if (gap >= MIN_GAP) edges[edge.id] = (edges[edge.id] ?? 0) + gap;
    });
  }
  let longest = 0;
  for (const s of Object.values(steps)) {
    s.ms = rounded(s.ms);
    if (!s.container) longest = Math.max(longest, s.ms);
  }
  for (const id of Object.keys(edges)) edges[id] = rounded(edges[id]!);
  return { steps, edges, pools, longest };
}
