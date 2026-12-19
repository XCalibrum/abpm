// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useState } from "react";
import { api } from "@/shared/api";

const processOf = new Map<string, Promise<string | null>>();

/** Właściciel formularza zadania (odnośnik tłumaczeń etykiet): `process:<proces>:step:<krok>`, znany po pobraniu przebiegu. */
export function useTaskScope(task: { run_id: string; step_id: string }): string | undefined {
  const [processId, setProcessId] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    let p = processOf.get(task.run_id);
    if (!p) {
      p = api<{ process_id: string | null }>(`/process-runs/${task.run_id}`).then((r) => r.process_id, () => null);
      processOf.set(task.run_id, p);
    }
    void p.then((id) => live && setProcessId(id));
    return () => {
      live = false;
    };
  }, [task.run_id]);
  return processId ? `process:${processId}:step:${task.step_id}` : undefined;
}
