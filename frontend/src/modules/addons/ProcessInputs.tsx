// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Pola startu procesu dla dodatków (`window.XBPM.panels.ProcessInputs`): ten sam formularz co przy „Uruchom”, żeby
 * dodatek mógł zapamiętać wartości i wystartować proces później.
 */
import { useEffect, useRef, useState } from "react";
import type { ProcessDetail } from "@/modules/process_editor/processApi";
import { FormFill, type Values } from "@/modules/forms";
import { inputsForm, startValues } from "@/modules/runs/startForm";
import { ProgressIndicator } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";

export function ProcessInputs({ processId, values, onChange }: { processId: string; values: Values; onChange: (values: Values) => void }) {
  const t = useT();
  const [process, setProcess] = useState<ProcessDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const latest = useRef({ values, onChange });
  latest.current = { values, onChange };

  useEffect(() => {
    let live = true;
    setProcess(null);
    setError(null);
    api<ProcessDetail>(`/processes/${processId}`).then(
      (p) => {
        if (!live) return;
        setProcess(p);
        // stałe z bloczka startowego i wartości domyślne, jak przy zwykłym uruchomieniu
        latest.current.onChange({ ...startValues(p), ...latest.current.values });
      },
      (e: unknown) => live && setError(humanMessage(e)),
    );
    return () => void (live = false);
  }, [processId]);

  if (error) return <p role="alert" className="text-sm text-danger">{error}</p>;
  if (!process || process.id !== processId) return <ProgressIndicator active />;
  const form = inputsForm(process);
  return form ? <FormFill form={form} translateScope={`process:${processId}:in`} values={values} onChange={onChange} label={t("run.inputs")} /> : null;
}
