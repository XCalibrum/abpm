// SPDX-License-Identifier: LicenseRef-ABPM
import { ChoiceField, InfoTip, InputField, Switch, TextArea } from "@/modules/design_system";
import { useLocale, useT } from "@/shared/i18n";
import { say, type ConnectorField, type Options } from "./connectors";

/** Pola połączenia według deklaracji łącznika. `onCommit` woła się po opuszczeniu pola albo od razu przy wyborze. */
export function ConnectorFields({ fields, value, onChange, onCommit, errorAt }: { fields: ConnectorField[]; value: Options; onChange: (next: Options) => void; onCommit?: (next: Options) => void; errorAt: (key: string) => string | undefined | null }) {
  const t = useT();
  const locale = useLocale();
  const set = (key: string, next: string | number | boolean) => {
    const all = { ...value, [key]: next };
    onChange(all);
    return all;
  };
  return (
    <div className="space-y-3" onBlur={onCommit ? () => onCommit(value) : undefined}>
      {fields.map((f) => {
        const label = say(f.label, locale);
        const info = say(f.hint, locale);
        const current = value[f.key];
        if (f.type === "boolean") return <Switch key={f.key} label={label} info={info || undefined} checked={current === true} onChange={(on) => { const all = set(f.key, on); onCommit?.(all); }} />;
        if (f.type === "choice")
          return (
            <div key={f.key} className="space-y-1">
              <span className="flex items-center gap-1 text-sm text-muted">
                {label}
                {info && <InfoTip text={info} label={`${t("info.more")}: ${label}`} />}
              </span>
              <ChoiceField label={label} value={String(current ?? "")} choices={(f.choices ?? []).map((c) => ({ value: c.value, label: say(c.label, locale) }))} onChange={(v) => { const all = set(f.key, v); onCommit?.(all); }} />
            </div>
          );
        if (f.multiline) 
          return (
            <div key={f.key} className="space-y-1">
              <TextArea label={label} value={String(current ?? "")} onChange={(v) => set(f.key, v)} rows={4} mono error={errorAt(f.key) ?? undefined} />
              {info && <p className="text-xs text-muted">{info}</p>}
            </div>
          );
        return <InputField key={f.key} label={label} info={info || undefined} type={f.type === "number" ? "number" : "text"} required={f.required} value={String(current ?? "")} onChange={(v) => set(f.key, f.type === "number" && v !== "" ? Number(v) : v)} error={errorAt(f.key) ?? undefined} />;
      })}
    </div>
  );
}
