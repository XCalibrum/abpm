// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useState } from "react";
import { ChoiceField, InfoTip, InputField, PickerChoiceField, Segmented, TextArea, type PickerSource } from "@/modules/design_system";
import { allFields, emptyForm, FormBuilder, isInput, type Form, type FieldType } from "@/modules/forms";
import { api } from "@/shared/api";
import { useT } from "@/shared/i18n";

/** Pola, które człowiek może wypełnić na stronie publicznej (serwer odrzuca resztę). */
export const PUBLIC_FIELDS: FieldType[] = ["text", "textarea", "number", "date", "boolean", "choice", "multi", "spacer", "info", "image"];

export interface FormTriggerState {
  form: Form;
  process_id: string;
  mapping: Record<string, string>;
  login_required: boolean;
  intro: string;
  done_message: string;
}

export const formState = (config?: Partial<FormTriggerState> | null): FormTriggerState => ({
  form: config?.form ?? emptyForm(),
  process_id: config?.process_id ?? "",
  mapping: config?.mapping ?? {},
  login_required: config?.login_required ?? false,
  intro: config?.intro ?? "",
  done_message: config?.done_message ?? "",
});

/** Konfiguracja do zapisu: mapowanie tylko dla pól, które nadal są w formularzu. */
export function formConfig(state: FormTriggerState): FormTriggerState {
  const keys = new Set(allFields(state.form).filter(isInput).map((f) => f.key));
  return { ...state, mapping: Object.fromEntries(Object.entries(state.mapping).filter(([, field]) => keys.has(field))) };
}

interface ProcessItem {
  id: string;
  name: string;
  folder_id?: string | null;
}
const PROCESS_SOURCE: PickerSource<ProcessItem> = { path: "/processes", folderScope: "processes", toItem: (p) => ({ id: p.id, label: p.name, folder_id: p.folder_id }) };

/** Parametry wejściowe wybranego procesu (z definicji procesu, bez rekordów i tabel, których formularz nie wypełni). */
function useProcessInputs(processId: string) {
  const [state, setState] = useState<{ id: string; name: string; inputs: { key: string; label: string }[] } | null>(null);
  useEffect(() => {
    if (!processId) {
      setState(null);
      return;
    }
    let live = true;
    api<{ name: string; spec: { inputs?: Form } }>(`/processes/${processId}`).then(
      (p) => {
        if (!live) return;
        const fields = allFields(p.spec.inputs ?? emptyForm()).filter((f) => isInput(f) && f.type !== "record" && f.type !== "table");
        setState({ id: processId, name: p.name, inputs: fields.map((f) => ({ key: f.key, label: f.label })) });
      },
      () => live && setState(null),
    );
    return () => {
      live = false;
    };
  }, [processId]);
  return state?.id === processId ? state : null;
}

/** Ustawienia wyzwalacza „Formularz”: proces do uruchomienia, mapowanie pól na jego parametry, logowanie, teksty. */
export function FormTriggerFields({ value, onChange, error }: { value: FormTriggerState; onChange: (v: FormTriggerState) => void; error?: string }) {
  const t = useT();
  const process = useProcessInputs(value.process_id);
  const fields = allFields(value.form).filter(isInput);
  const set = (patch: Partial<FormTriggerState>) => onChange({ ...value, ...patch });
  return (
    <div className="space-y-4">
      <PickerChoiceField label={t("trigger.form.process")} source={PROCESS_SOURCE} value={value.process_id || null} currentLabel={process?.name} onChange={(id) => set({ process_id: id, mapping: {} })} />
      {error && <p className="text-xs text-danger">{error}</p>}
      {process && process.inputs.length > 0 && (
        <fieldset className="space-y-2">
          <legend className="flex items-center gap-1 text-sm text-muted">
            {t("trigger.form.mapping")}
            <InfoTip text={t("trigger.form.mapping_hint")} label={`${t("info.more")}: ${t("trigger.form.mapping")}`} />
          </legend>
          {process.inputs.map((param) => {
            const same = fields.find((f) => f.key === param.key)?.label;
            const choices = [{ value: "", label: same ? t("trigger.form.same_key", { name: same }) : t("trigger.form.not_filled") }, ...fields.map((f) => ({ value: f.key, label: f.label }))];
            return (
              <ChoiceField
                key={param.key}
                label={t("trigger.form.param_field", { name: param.label || param.key })}
                choices={choices}
                value={value.mapping[param.key] ?? ""}
                onChange={(field) => {
                  const rest = Object.fromEntries(Object.entries(value.mapping).filter(([key]) => key !== param.key));
                  set({ mapping: field ? { ...rest, [param.key]: field } : rest });
                }}
              />
            );
          })}
        </fieldset>
      )}
      <Segmented<"open" | "login">
        label={t("trigger.form.access")}
        value={value.login_required ? "login" : "open"}
        onChange={(v) => set({ login_required: v === "login" })}
        options={[
          { value: "open", label: t("trigger.form.access.open") },
          { value: "login", label: t("trigger.form.access.login") },
        ]}
      />
      <TextArea label={t("trigger.form.intro")} value={value.intro} onChange={(intro) => set({ intro })} rows={2} />
      <InputField label={t("trigger.form.done")} value={value.done_message} onChange={(done_message) => set({ done_message })} placeholder={t("trigger.form.done_placeholder")} />
    </div>
  );
}

/** Pola formularza: kreator z paletą ograniczoną do tego, co da się wypełnić na stronie publicznej. */
export function FormTriggerBuilder({ value, onChange }: { value: FormTriggerState; onChange: (v: FormTriggerState) => void }) {
  return <FormBuilder form={value.form} onChange={(form) => onChange({ ...value, form })} allowed={PUBLIC_FIELDS} />;
}

