// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useState } from "react";
import { api, humanMessage } from "@/shared/api";

/** Dane komponentu strony. `extra` to dodatkowe parametry (np. okno kalendarza), `version` wymusza ponowny odczyt
 *  po zapisie na tej stronie. */
export function useData<T>(pageId: string, componentId: string, params: Record<string, string>, enabled: boolean, offset = 0, extra = "", version = 0) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const key = JSON.stringify(params);
  useEffect(() => {
    if (!enabled) return;
    const ctrl = new AbortController();
    const parts = [key === "{}" ? "" : `params=${encodeURIComponent(key)}`, offset > 0 ? `offset=${offset}` : "", extra].filter(Boolean);
    const q = parts.length ? `?${parts.join("&")}` : "";
    api<T>(`/pages/${pageId}/components/${componentId}/data${q}`, { signal: ctrl.signal }).then(
      (d) => {
        setData(d);
        setError(null);
      },
      (e: unknown) => {
        if ((e as Error).name !== "AbortError") setError(humanMessage(e));
      },
    );
    return () => ctrl.abort();
  }, [pageId, componentId, key, enabled, offset, extra, version]);
  return { data, error };
}
