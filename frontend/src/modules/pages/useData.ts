// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useState } from "react";
import { api, humanMessage } from "@/shared/api";
import { usePageApi } from "./pageApi";

/** Krótszych odczytów nie zaznaczamy, bo loader tylko by mignął. */
const REFRESH_DELAY_MS = 120;

/** Dane komponentu strony. `refreshing` mówi, że na ekranie stoją jeszcze poprzednie dane, a nowe są w drodze. `extra` to dodatkowe parametry (np. okno kalendarza), `version` wymusza ponowny odczyt
 *  po zapisie na tej stronie. */
export function useData<T>(pageId: string, componentId: string, params: Record<string, string>, enabled: boolean, offset = 0, extra = "", version = 0) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const key = JSON.stringify(params);
  const base = usePageApi().base(pageId);
  useEffect(() => {
    if (!enabled) return;
    const ctrl = new AbortController();
    const timer = window.setTimeout(() => setRefreshing(true), REFRESH_DELAY_MS);
    const done = () => {
      window.clearTimeout(timer);
      setRefreshing(false);
    };
    const parts = [key === "{}" ? "" : `params=${encodeURIComponent(key)}`, offset > 0 ? `offset=${offset}` : "", extra].filter(Boolean);
    const q = parts.length ? `?${parts.join("&")}` : "";
    api<T>(`${base}/components/${componentId}/data${q}`, { signal: ctrl.signal }).then(
      (d) => {
        setData(d);
        setError(null);
        done();
      },
      (e: unknown) => {
        if ((e as Error).name === "AbortError") return;
        setError(humanMessage(e));
        done();
      },
    );
    return () => {
      window.clearTimeout(timer);
      ctrl.abort();
    };
  }, [base, componentId, key, enabled, offset, extra, version]);
  return { data, error, refreshing: refreshing && (data !== null || error !== null) };
}
