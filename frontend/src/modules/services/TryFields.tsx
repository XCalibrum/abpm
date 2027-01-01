// SPDX-License-Identifier: LicenseRef-ABPM
import { ChoiceField, InputField, Switch, TextArea } from "@/modules/design_system";
import type { TryField } from "./tryArgs";

/** Pola argumentów próbnego wywołania. */
export function TryFields({ fields, values, onChange }: { fields: TryField[]; values: Record<string, string>; onChange: (key: string, value: string) => void }) {
  return (
    <>
      {fields.map((f) => {
        const v = values[f.key] ?? "";
        const label = f.required ? `${f.name} *` : f.name;
        let input;
        if (f.kind === "boolean") input = <Switch label={f.name} checked={v === "true"} onChange={(on) => onChange(f.key, on ? "true" : "false")} />;
        else if (f.kind === "enum") input = <ChoiceField label={label} value={v || null} choices={f.options.map((o) => ({ value: o, label: o }))} onChange={(x) => onChange(f.key, x)} />;
        else if (f.kind === "json") input = <TextArea label={label} value={v} onChange={(x) => onChange(f.key, x)} rows={4} mono />;
        else input = <InputField label={f.name} required={f.required} type={f.kind === "text" ? "text" : "number"} step={f.kind === "integer" ? 1 : "any"} value={v} onChange={(x) => onChange(f.key, x)} />;
        return (
          <div key={f.key} className="space-y-1">
            {input}
            {f.description && f.description.trim().toLowerCase() !== f.name.toLowerCase() && <p className="text-xs text-muted">{f.description}</p>}
          </div>
        );
      })}
    </>
  );
}
