// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useState } from "react";
import { api } from "@/shared/api";
import type { PoolOut, ProcessDetail, ProcessSpec } from "./processApi";

export interface StartAgent {
  id: string;
  name: string;
  avatar?: PoolOut["avatar"];
}

/**
 * Agent, który zaczyna pracę w procesie: pierwszy krok po starcie z agentem, a gdy pierwszy krok go nie ma
 * (np. oczekiwanie), pierwszy osiągalny przejściami „dalej” krok z agentem.
 */
export function firstAgent(detail: ProcessDetail): StartAgent | null {
  const { spec } = detail;
  const seen = new Set<string>();
  const queue = spec.start ? [spec.start] : [];
  while (queue.length) {
    const id = queue.shift()!;
    if (seen.has(id)) continue;
    seen.add(id);
    const step = spec.steps.find((s) => s.id === id);
    if (!step) continue;
    const pool = spec.pools.find((p) => p.id === step.pool);
    if (pool?.agent_id && step.kind !== "end") {
      const out = detail.pools.find((p) => p.id === pool.id);
      return { id: pool.agent_id, name: out?.agent_name ?? pool.name, avatar: out?.avatar ?? null };
    }
    queue.push(...spec.edges.filter((e) => e.source === id && e.kind === "next").map((e) => e.target));
  }
  return null;
}

// pamięć na czas edycji: każdy podproces pobierany raz
const cache = new Map<string, Promise<StartAgent | null>>();

export function startAgentOf(processId: string): Promise<StartAgent | null> {
  let hit = cache.get(processId);
  if (!hit) {
    hit = api<ProcessDetail>(`/processes/${processId}`).then(firstAgent, () => null);
    cache.set(processId, hit);
  }
  return hit;
}

/** Agent startowy dla każdego podprocesu wskazanego w krokach „Uruchom proces” (po id procesu). */
export function useSubprocessStarts(spec: ProcessSpec): Record<string, StartAgent | null> {
  const [starts, setStarts] = useState<Record<string, StartAgent | null>>({});
  const ids = [...new Set(spec.steps.filter((s) => s.kind === "subprocess" && s.process_id).map((s) => s.process_id!))].sort().join(",");
  useEffect(() => {
    let alive = true;
    const list = ids ? ids.split(",") : [];
    Promise.all(list.map(async (id) => [id, await startAgentOf(id)] as const)).then((pairs) => alive && setStarts(Object.fromEntries(pairs)));
    return () => {
      alive = false;
    };
  }, [ids]);
  return starts;
}
