// SPDX-License-Identifier: LicenseRef-ABPM
import { useCallback, useEffect, useRef, useState } from "react";
import { useVersioned } from "@/modules/presence";
import { api, ApiError, humanMessage } from "@/shared/api";
import { t } from "@/shared/i18n";
import type { ProcessDetail, ProcessSpec } from "./processApi";

/** Komunikaty błędu zapisu: ogólny + uwagi pól (422). */
export const saveMessages = (e: unknown) => (e instanceof ApiError && e.issues.length ? [e.message, ...e.issues.map((i) => i.message)] : [humanMessage(e)]);

/** Cała definicja albo przepis na nią (nakładany na bieżącą, `null` = nie ma już czego zmieniać). */
export type SpecChange = ProcessSpec | ((spec: ProcessSpec) => ProcessSpec | null);

/**
 * Proces + zapis całej definicji (`PUT`). Konflikt zapisu i cudze zmiany obsługuje `useVersioned`: po konflikcie można
 * wczytać cudzą wersję (`load`) albo zapisać mimo to (`overwrite`, przepis nakłada się na najnowszy szkic).
 */
export function useProcess(processId: string, { dirty }: { dirty?: () => boolean } = {}) {
  const [process, setProcess] = useState<ProcessDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saveErrors, setSaveErrors] = useState<string[]>([]);
  const latest = useRef<ProcessSpec | null>(null);
  const current = useRef<ProcessDetail | null>(null);
  const rejected = useRef<SpecChange | null>(null);

  const put = useCallback((next: ProcessDetail | null) => {
    current.current = next;
    setProcess(next);
  }, []);
  const show = useCallback(
    (fresh: ProcessDetail) => {
      latest.current = fresh.spec;
      put(fresh);
    },
    [put],
  );
  const version = useVersioned<ProcessDetail>({
    kind: "process",
    id: processId,
    load: () => api<ProcessDetail>(`/processes/${processId}`),
    adopt: show,
    dirty: () => dirty?.() ?? false,
    // ta sama definicja, inne metadane (publikacja, widoczność)
    same: (fresh) => put({ ...fresh, spec: current.current?.spec ?? fresh.spec }),
    onError: (message) => setSaveErrors([message]),
  });
  const { seen, write, rebase, reload } = version;
  const adopt = useCallback(
    (fresh: ProcessDetail) => {
      seen(fresh);
      show(fresh);
    },
    [seen, show],
  );

  useEffect(() => {
    api<ProcessDetail>(`/processes/${processId}`).then(adopt, (e: unknown) => setError(humanMessage(e)));
  }, [processId, adopt]);

  /** Zapis w tle (edytor); zwraca zapisany proces albo `null` przy błędzie. */
  const save = useCallback(
    async (change: SpecChange): Promise<ProcessDetail | null> => {
      const before = current.current;
      const spec = typeof change === "function" ? (before ? change(before.spec) : null) : change;
      if (!spec) {
        setSaveErrors([t("process.sync.gone")]);
        return null;
      }
      latest.current = spec;
      if (before) put({ ...before, spec, name: spec.name });
      try {
        const saved = await write((query) => api<ProcessDetail>(`/processes/${processId}${query}`, { method: "PUT", body: spec }));
        if (!saved) rejected.current = change;
        // późniejsza zmiana czeka w kolejce — nie cofaj jej odpowiedzią na wcześniejszą
        else put(latest.current === spec ? saved : { ...saved, spec: latest.current ?? saved.spec });
        setSaveErrors([]);
        return saved;
      } catch (e) {
        setSaveErrors(saveMessages(e));
        return null;
      }
    },
    [processId, put, write],
  );

  /** Wczytuje szkic zmieniony na serwerze (przez agenta). */
  const refresh = useCallback(async () => {
    const fresh = await rebase();
    if (fresh) show(fresh);
    return fresh;
  }, [rebase, show]);

  /** Porzuca zmiany z ekranu i pokazuje cudzą wersję. */
  const load = useCallback(async () => {
    if (!(await reload())) return;
    rejected.current = null;
    setSaveErrors([]);
  }, [reload]);

  /** Zapisuje mimo cudzej zmiany: przepis nakłada się na najnowszą wersję (reszta zmian innych zostaje). */
  const overwrite = useCallback(async () => {
    const change = rejected.current;
    if (!(await refresh())) return null;
    return change ? save(change) : null;
  }, [refresh, save]);

  const { settle, conflict, stale, epoch } = version;
  return { process, error, saveErrors, save, replace: adopt, settle, refresh, conflict, stale, epoch, load, overwrite };
}
