// SPDX-License-Identifier: LicenseRef-ABPM
import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError, humanMessage } from "@/shared/api";
import type { ProcessDetail, ProcessSpec } from "./processApi";

/** Komunikaty błędu zapisu: ogólny + uwagi pól (422). */
export const saveMessages = (e: unknown) => (e instanceof ApiError && e.issues.length ? [e.message, ...e.issues.map((i) => i.message)] : [humanMessage(e)]);

/**
 * Proces + zapis całej definicji (`PUT`). Zapisy idą po kolei, ostatnia zmiana wygrywa —
 * edytor zapisuje od razu po zmianie (nazwa, przeciągnięcie kroku).
 */
export function useProcess(processId: string) {
  const [process, setProcess] = useState<ProcessDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saveErrors, setSaveErrors] = useState<string[]>([]);
  const queue = useRef<Promise<ProcessDetail | null>>(Promise.resolve(null));
  const latest = useRef<ProcessSpec | null>(null);

  useEffect(() => {
    api<ProcessDetail>(`/processes/${processId}`).then(setProcess, (e: unknown) => setError(humanMessage(e)));
  }, [processId]);

  /** Zapis w tle (edytor); zwraca zapisany proces albo `null` przy błędzie. */
  const save = useCallback(
    (spec: ProcessSpec): Promise<ProcessDetail | null> => {
      latest.current = spec;
      setProcess((p) => (p ? { ...p, spec, name: spec.name } : p));
      queue.current = queue.current.then(async () => {
        try {
          const saved = await api<ProcessDetail>(`/processes/${processId}`, { method: "PUT", body: spec });
          // późniejsza zmiana czeka w kolejce — nie cofaj jej odpowiedzią na wcześniejszą
          setProcess(latest.current === spec ? saved : { ...saved, spec: latest.current ?? saved.spec });
          setSaveErrors([]);
          return saved;
        } catch (e) {
          setSaveErrors(saveMessages(e));
          return null;
        }
      });
      return queue.current;
    },
    [processId],
  );
  /** Czeka na zapisy w toku (zanim agent zacznie czytać szkic). */
  const settle = useCallback(() => queue.current, []);

  const asked = useRef(0);
  /** Wczytuje szkic zmieniony na serwerze (przez agenta). Starsza odpowiedź nie nadpisuje nowszej. */
  const refresh = useCallback(async () => {
    const mine = ++asked.current;
    try {
      const fresh = await api<ProcessDetail>(`/processes/${processId}`);
      if (mine === asked.current) setProcess(fresh);
      return fresh;
    } catch (e) {
      if (mine === asked.current) setSaveErrors([humanMessage(e)]);
      return null;
    }
  }, [processId]);
  return { process, error, saveErrors, save, replace: setProcess, settle, refresh };
}
