// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useRef, useState } from "react";
import { api } from "@/shared/api";
import { useLiveReload, useLiveSelector } from "@/shared/live";
import { savedLocally } from "@/shared/saveStatus";

export interface AgentActivity {
  running: number;
  queued: number;
  last_hour: number;
  last_day: number;
  avg_ms: number | null;
  limit: number;
}

/** Ścieżki katalogów agenta (backend oddaje je tylko administratorowi). */
export interface AgentDirs {
  /** stały katalog agenta: `<data_dir>/agents/<agent_id>/` — przeżywa uruchomienia */
  home_dir: string;
  /** katalog roboczy ostatniego przebiegu: `<data_dir>/runs/…`; null, gdy nie było uruchomień */
  last_workdir: string | null;
}

const POLL_MS = 5000;
/** Statystyki dobowe nie płyną strumieniem, więc przy działającym strumieniu odświeżamy je rzadziej. */
const LIVE_POLL_MS = 30000;

/**
 * Obciążenie agenta. Liczniki trwających i czekających zadań płyną ze strumienia na żywo (migawka i zdarzenia),
 * a odpytywanie zostaje rezerwą (gdy strumień offline) i źródłem statystyk dobowych. Tylko gdy karta jest widoczna.
 */
export function useAgentActivity(agentId: string, enabled = true): AgentActivity | null {
  const [activity, setActivity] = useState<AgentActivity | null>(null);
  const loadRef = useRef<() => void>(() => undefined);
  const live = useLiveReload((e) => e.agent_id === agentId && e.kind === "run.finished", () => loadRef.current());
  // zakodowane liczby: -1 przed pierwszą migawką, potem trwające * 10000 + czekające
  const counts = useLiveSelector((s) => {
    if (!s.loaded) return -1;
    let running = 0;
    let queued = 0;
    for (const r of Object.values(s.runs)) {
      if (r.agent_id !== agentId) continue;
      if (r.status === "running") running += 1;
      else queued += 1;
    }
    return running * 10000 + queued;
  });
  useEffect(() => {
    if (!enabled) return;
    let alive = true;
    const load = () => {
      if (document.visibilityState === "hidden") return;
      api<AgentActivity>(`/agents/${agentId}/activity`).then(
        (a) => alive && setActivity(a),
        () => undefined,
      );
    };
    loadRef.current = load;
    load();
    const timer = setInterval(load, live ? LIVE_POLL_MS : POLL_MS);
    document.addEventListener("visibilitychange", load);
    return () => {
      alive = false;
      clearInterval(timer);
      document.removeEventListener("visibilitychange", load);
    };
  }, [agentId, enabled, live]);
  if (activity && live && counts >= 0) return { ...activity, running: Math.floor(counts / 10000), queued: counts % 10000 };
  return activity;
}

/** Ścieżki katalogów agenta — tylko dla administratora (backend zwraca 403 dla innych);
 *  błąd (np. starszy backend bez trasy) jest po cichu pomijany, wiersze po prostu się nie pojawiają. */
export function useAgentDirs(agentId: string | undefined, enabled: boolean): AgentDirs | null {
  const [dirs, setDirs] = useState<AgentDirs | null>(null);
  useEffect(() => {
    if (!enabled || !agentId) return;
    let alive = true;
    api<AgentDirs>(`/agents/${agentId}/dirs`).then((d) => alive && setDirs(d), () => undefined);
    return () => {
      alive = false;
    };
  }, [agentId, enabled]);
  return dirs;
}

/** Wariant animacji ośmiornicy (preferencja przeglądarki, przełącznik w Ustawieniach): macki albo statki. */
const VARIANT_KEY = "abpm.octopus";
export type OctopusVariant = "arms" | "ships";
export const readOctopusVariant = (): OctopusVariant => {
  try {
    return localStorage.getItem(VARIANT_KEY) === "ships" ? "ships" : "arms";
  } catch {
    return "arms";
  }
};
export const saveOctopusVariant = (v: OctopusVariant) => {
  try {
    localStorage.setItem(VARIANT_KEY, v);
    savedLocally();
  } catch {
    /* preferencja tylko na tę sesję */
  }
};
