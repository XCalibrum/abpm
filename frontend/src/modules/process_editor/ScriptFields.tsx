// SPDX-License-Identifier: LicenseRef-ABPM
import { Plus, Trash2 } from "lucide-react";
import { Button, Card, TextArea, TextField } from "@/modules/design_system";
import { useT } from "@/shared/i18n";
import type { Step } from "./processApi";
import { SourceButton } from "./SourcePicker";

/** Ustawienia kroku „Skrypt”: wartości z przebiegu pod nazwami i kod, który z nich liczy wynik bez AI. */
export interface ScriptDraft {
  script: string;
  inputs: { name: string; source: string }[];
}

const TEMPLATE = 'def main(data):\n    return {"text": "..."}\n';

export const scriptDraftOf = (s: Step): ScriptDraft => ({ script: s.script || TEMPLATE, inputs: Object.entries(s.script_inputs ?? {}).map(([name, source]) => ({ name, source })) });

export const applyScriptDraft = (step: Step, d: ScriptDraft): Step => ({
  ...step,
  script: d.script,
  script_inputs: Object.fromEntries(d.inputs.filter((i) => i.name.trim() && i.source.trim()).map((i) => [i.name.trim(), i.source])),
});

export function ScriptFields({ draft, setDraft }: { draft: ScriptDraft; setDraft: (d: ScriptDraft) => void }) {
  const t = useT();
  const change = (i: number, patch: Partial<ScriptDraft["inputs"][number]>) => setDraft({ ...draft, inputs: draft.inputs.map((row, n) => (n === i ? { ...row, ...patch } : row)) });
  return (
    <div className="space-y-4">
      <Card title={t("script.inputs")}>
        <div className="space-y-2">
          {draft.inputs.map((row, i) => (
            <div key={i} className="grid grid-cols-[minmax(0,1fr)_minmax(0,2fr)_auto] items-end gap-2">
              <TextField label={t("script.name")} value={row.name} onCommit={(name) => change(i, { name })} />
              <SourceButton label={row.name || t("script.name")} value={row.source} onChange={(source) => change(i, { source })} />
              <Button variant="ghost" aria-label={t("script.remove", { name: row.name })} onClick={() => setDraft({ ...draft, inputs: draft.inputs.filter((_, n) => n !== i) })}>
                <Trash2 size={14} aria-hidden />
              </Button>
            </div>
          ))}
          <Button variant="secondary" onClick={() => setDraft({ ...draft, inputs: [...draft.inputs, { name: "", source: "" }] })}>
            <Plus size={14} aria-hidden />
            {t("script.add")}
          </Button>
        </div>
      </Card>
      <TextArea mono label={t("script.code")} value={draft.script} onChange={(script) => setDraft({ ...draft, script })} rows={14} />
      <p className="text-xs text-muted">{t("script.hint")}</p>
    </div>
  );
}
