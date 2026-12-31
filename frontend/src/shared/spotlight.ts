// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Wskazany element na liście (krok „Prezentuj” przewodnika): lista pod `base` pokazuje się bez zapamiętanych
 * filtrów, otwiera folder i stronę z elementem i obrysowuje go. Filtry wracają po wyjściu z listy.
 */
import { useEffect, useSyncExternalStore } from "react";
import { resumeFilters, suspendFilters } from "./filterState";

export interface Spotlight {
  base: string;
  id: string;
  name: string;
  /** obramowanie widoczne (znika po zamknięciu dymka, lista zostaje bez filtrów do wyjścia z niej) */
  framed: boolean;
  /** kolejne wskazanie tego samego elementu szuka go od nowa */
  nonce: number;
}

let current: Spotlight | null = null;
let arrived = false;
let count = 0;
const listeners = new Set<() => void>();

function publish(next: Spotlight | null) {
  current = next;
  listeners.forEach((cb) => cb());
}

export function showSpotlight(target: { base: string; id: string; name: string } | null): void {
  if (current) resumeFilters(current.base);
  arrived = false;
  if (target) suspendFilters(target.base);
  publish(target ? { ...target, framed: true, nonce: ++count } : null);
}

export function unframeSpotlight(): void {
  if (current?.framed) publish({ ...current, framed: false });
}

export function useSpotlight(): Spotlight | null {
  return useSyncExternalStore(
    (cb) => {
      listeners.add(cb);
      return () => listeners.delete(cb);
    },
    () => current,
    () => null,
  );
}

/** W powłoce aplikacji: kończy wskazanie, gdy użytkownik wyjdzie z listy, na którą go zaprowadziło. */
export function useSpotlightLeave(pathname: string): void {
  const spot = useSpotlight();
  useEffect(() => {
    if (!spot) return;
    if (pathname === spot.base) arrived = true;
    else if (arrived) showSpotlight(null);
  }, [pathname, spot]);
}
