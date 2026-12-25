// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useState } from "react";
import { api } from "@/shared/api";

const processOf = new Map<string, Promise<string | null>>();

/** Właściciel formularza zadania (odnośnik tłumaczeń etykiet): `process:<proces>:step:<krok>`, znany po pobraniu przebiegu. */
export function useTaskScope(task: { run_id: string; step_id: string } | null): string | undefined {
  const [processId, setProcessId] = useState<string | null>(null);
  const runId = task?.run_id;
  useEffect(() => {
    if (!runId) return;
    let live = true;
    let p = processOf.get(runId);
    if (!p) {
      p = api<{ process_id: string | null }>(`/process-runs/${runId}`).then((r) => r.process_id, () => null);
      processOf.set(runId, p);
    }
    void p.then((id) => live && setProcessId(id));
    return () => {
      live = false;
    };
  }, [runId]);
  return task && processId ? `process:${processId}:step:${task.step_id}` : undefined;
}
