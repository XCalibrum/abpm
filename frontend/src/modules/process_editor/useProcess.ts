// SPDX-License-Identifier: LicenseRef-ABPM
import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError, humanMessage } from "@/shared/api";
import { t } from "@/shared/i18n";
import { useElementLive } from "@/shared/live";
import type { ProcessDetail, ProcessSpec } from "./processApi";

/** Komunikaty błędu zapisu: ogólny + uwagi pól (422). */
export const saveMessages = (e: unknown) => (e instanceof ApiError && e.issues.length ? [e.message, ...e.issues.map((i) => i.message)] : [humanMessage(e)]);

/** Cała definicja albo przepis na nią (nakładany na bieżącą, `null` = nie ma już czego zmieniać). */
export type SpecChange = ProcessSpec | ((spec: ProcessSpec) => ProcessSpec | null);

/**
 * Proces + zapis całej definicji (`PUT`). Zapisy idą po kolei, a serwer odrzuca zapis z nieaktualnej wersji
 * szkicu (`conflict`): wtedy można wczytać cudzą wersję (`load`) albo zapisać mimo to (`overwrite`). Zmiana u kogoś
 * innego pojawia się od razu, chyba że `dirty()` mówi, że na ekranie są niezapisane dane (`stale`).
 */
export function useProcess(processId: string, { dirty }: { dirty?: () => boolean } = {}) {
  const [process, setProcess] = useState<ProcessDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saveErrors, setSaveErrors] = useState<string[]>([]);
  const [conflict, setConflict] = useState(false);
  const [stale, setStale] = useState(false);
  /** rośnie, gdy ekran wczytał cudzą wersję: formularze z własnym stanem zakładają się od nowa */
  const [epoch, setEpoch] = useState(0);
  const queue = useRef<Promise<ProcessDetail | null>>(Promise.resolve(null));
  const latest = useRef<ProcessSpec | null>(null);
  /** wersja szkicu, na której stoją zmiany na ekranie */
  const base = useRef<string | undefined>(undefined);
  const current = useRef<ProcessDetail | null>(null);
  const rejected = useRef<SpecChange | null>(null);
  const writing = useRef(0);
  const dirtyRef = useRef(dirty);
  dirtyRef.current = dirty;

  const put = useCallback((next: ProcessDetail | null) => {
    current.current = next;
    setProcess(next);
  }, []);
  const adopt = useCallback(
    (fresh: ProcessDetail) => {
      base.current = fresh.revision;
      latest.current = fresh.spec;
      put(fresh);
    },
    [put],
  );

  useEffect(() => {
    api<ProcessDetail>(`/processes/${processId}`).then(adopt, (e: unknown) => setError(humanMessage(e)));
  }, [processId, adopt]);

  /** Zapis w tle (edytor); zwraca zapisany proces albo `null` przy błędzie. */
  const save = useCallback(
    (change: SpecChange): Promise<ProcessDetail | null> => {
      const before = current.current;
      const spec = typeof change === "function" ? (before ? change(before.spec) : null) : change;
      if (!spec) {
        setSaveErrors([t("process.sync.gone")]);
        return Promise.resolve(null);
      }
      latest.current = spec;
      if (before) put({ ...before, spec, name: spec.name });
      writing.current += 1;
      queue.current = queue.current.then(async () => {
        try {
          const version = base.current;
          const saved = await api<ProcessDetail>(`/processes/${processId}${version ? `?base=${version}` : ""}`, { method: "PUT", body: spec });
          base.current = saved.revision;
          // późniejsza zmiana czeka w kolejce — nie cofaj jej odpowiedzią na wcześniejszą
          put(latest.current === spec ? saved : { ...saved, spec: latest.current ?? saved.spec });
          setSaveErrors([]);
          setConflict(false);
          setStale(false);
          return saved;
        } catch (e) {
          if (e instanceof ApiError && e.code === "processes.stale") {
            rejected.current = change;
            setConflict(true);
            setSaveErrors([]);
          } else setSaveErrors(saveMessages(e));
          return null;
        } finally {
          writing.current -= 1;
        }
      });
      return queue.current;
    },
    [processId, put],
  );
  /** Czeka na zapisy w toku (zanim agent zacznie czytać szkic). */
  const settle = useCallback(() => queue.current, []);

  const asked = useRef(0);
  const fetchFresh = useCallback(async () => {
    const mine = ++asked.current;
    try {
      const fresh = await api<ProcessDetail>(`/processes/${processId}`);
      return mine === asked.current ? fresh : null;
    } catch (e) {
      if (mine === asked.current) setSaveErrors([humanMessage(e)]);
      return null;
    }
  }, [processId]);

  /** Wczytuje szkic zmieniony na serwerze (przez agenta). Starsza odpowiedź nie nadpisuje nowszej. */
  const refresh = useCallback(async () => {
    const fresh = await fetchFresh();
    if (fresh) adopt(fresh);
    return fresh;
  }, [fetchFresh, adopt]);

  /** Porzuca zmiany z ekranu i pokazuje cudzą wersję. */
  const load = useCallback(async () => {
    const fresh = await fetchFresh();
    if (!fresh) return;
    adopt(fresh);
    rejected.current = null;
    setConflict(false);
    setStale(false);
    setSaveErrors([]);
    setEpoch((n) => n + 1);
  }, [fetchFresh, adopt]);

  /** Zapisuje mimo cudzej zmiany: przepis nakłada się na najnowszą wersję (reszta zmian innych zostaje). */
  const overwrite = useCallback(async () => {
    const change = rejected.current;
    const fresh = await fetchFresh();
    if (!fresh) return null;
    adopt(fresh);
    setConflict(false);
    setStale(false);
    return change ? save(change) : null;
  }, [fetchFresh, adopt, save]);

  useElementLive("process", processId, () => {
    void (async () => {
      await queue.current;
      const fresh = await fetchFresh();
      if (!fresh || writing.current > 0) return;
      if (fresh.revision === base.current) {
        // ta sama definicja, inne metadane (publikacja, widoczność)
        put({ ...fresh, spec: current.current?.spec ?? fresh.spec });
      } else if (rejected.current || dirtyRef.current?.()) {
        setStale(true);
      } else {
        adopt(fresh);
        setStale(false);
        setEpoch((n) => n + 1);
      }
    })();
  });

  const replace = useCallback((next: ProcessDetail) => adopt(next), [adopt]);
  return { process, error, saveErrors, save, replace, settle, refresh, conflict, stale, epoch, load, overwrite };
}
