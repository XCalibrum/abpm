// SPDX-License-Identifier: LicenseRef-ABPM
import { useCallback, useMemo, useState } from "react";
import type { ProcessSpec } from "./processApi";
import { computeMuted, pruneRoots, unmuteRoots, type Muted } from "./muting";
import { savedLocally } from "@/shared/saveStatus";

export const DIM_KEY = "abpm.canvas.dim";
export const mutedKey = (processId: string) => `abpm.muted.${processId}`;
export const DIM_MIN = 0.05;
export const DIM_MAX = 0.6;
export const DIM_DEFAULT = 0.25;

const clampDim = (v: number) => Math.round(Math.min(DIM_MAX, Math.max(DIM_MIN, v)) * 100) / 100;

function readJson(key: string): unknown {
  try {
    const raw = window.localStorage.getItem(key);
    return raw === null ? null : (JSON.parse(raw) as unknown);
  } catch {
    return null;
  }
}

function write(key: string, value: unknown) {
  try {
    if (value === null) window.localStorage.removeItem(key);
    else {
      window.localStorage.setItem(key, JSON.stringify(value));
      savedLocally();
    }
  } catch {
    /* bez dostępu do pamięci przeglądarki stan żyje tylko w pamięci strony */
  }
}

const readRoots = (processId: string): string[] => {
  const v = readJson(mutedKey(processId));
  return Array.isArray(v) ? v.filter((x): x is string => typeof x === "string") : [];
};
const readDim = (): number => {
  const v = readJson(DIM_KEY);
  return typeof v === "number" && Number.isFinite(v) ? clampDim(v) : DIM_DEFAULT;
};

export interface MutedView {
  muted: Muted;
  roots: string[];
  dimLevel: number;
  /** wygaś ścieżkę od przewodu albo odsłoń ją; zwraca `true`, gdy przewód jest teraz wygaszony */
  toggle: (edgeId: string) => boolean;
  setRoots: (roots: string[]) => void;
  setDimLevel: (v: number) => void;
}

/**
 * Wygaszone ścieżki procesu i poziom przygaszenia. Stan osobisty, w pamięci przeglądarki
 * (lista korzeni per proces, poziom globalnie), nie trafia do definicji procesu.
 */
export function useMuted(processId: string, spec: ProcessSpec): MutedView {
  const [stored, setStored] = useState<{ id: string; roots: string[] }>(() => ({ id: processId, roots: readRoots(processId) }));
  const [dimLevel, setDim] = useState(readDim);
  // inny proces w tym samym komponencie: wczytaj jego korzenie (aktualizacja stanu w trakcie renderu)
  if (stored.id !== processId) setStored({ id: processId, roots: readRoots(processId) });
  const current = stored.roots;
  const roots = useMemo(() => pruneRoots(spec, current), [spec, current]);
  const muted = useMemo(() => computeMuted(spec, roots), [spec, roots]);

  const setRoots = useCallback(
    (next: string[]) => {
      setStored({ id: processId, roots: next });
      write(mutedKey(processId), next.length ? next : null);
    },
    [processId],
  );
  const toggle = useCallback(
    (edgeId: string) => {
      if (muted.edges.has(edgeId)) {
        setRoots(unmuteRoots(spec, roots, edgeId));
        return false;
      }
      setRoots([...roots, edgeId]);
      return true;
    },
    [muted, roots, spec, setRoots],
  );
  const setDimLevel = useCallback((v: number) => {
    const d = clampDim(v);
    setDim(d);
    write(DIM_KEY, d);
  }, []);
  return { muted, roots, dimLevel, toggle, setRoots, setDimLevel };
}
