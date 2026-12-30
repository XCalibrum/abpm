// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useState } from "react";
import { Button, ChoiceField, FilterBuilder, InputField, PickerChoiceField, ProgressIndicator, type FilterCondition, type FilterGroup, type PickerSource } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";

export interface Source {
  object_id: string;
  email_field: string;
  name_field: string;
  language_field: string;
  filters: FilterGroup;
  /** `{pole formularza: pole obiektu}` */
  prefill: Record<string, string>;
}

interface ObjectField {
  key: string;
  label: string;
  type: string;
  hidden?: boolean;
  confidential?: boolean;
  options?: (string | { key: string; label: string })[];
}
interface FormField {
  key: string;
  label: string;
  type: string;
}

const OBJECTS: PickerSource<{ id: string; key: string; name: string }> = {
  path: "/objects",
  toItem: (o) => ({ id: o.id, label: o.name, detail: o.key }),
};
const NOT_INPUT = new Set(["spacer", "info", "image", "table", "file"]);

/** Skąd są goście: obiekt, którego rekordy wchodzą z kodem, filtr i pola formularza wypełniane z rekordu. */
export function GuestSource({ serviceId, value, onChange }: { serviceId: string; value: Source; onChange: (next: Source) => void }) {
  const t = useT();
  const [object, setObject] = useState<{ name: string; fields: ObjectField[] } | null>(null);
  const [formFields, setFormFields] = useState<FormField[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!serviceId) return;
    api<{ config?: { form?: { sections: { fields: FormField[] }[] } } }>(`/trigger-services/${serviceId}`).then(
      (svc) => setFormFields((svc.config?.form?.sections ?? []).flatMap((s) => s.fields).filter((f) => !NOT_INPUT.has(f.type))),
      () => setFormFields([]),
    );
  }, [serviceId]);
  useEffect(() => {
    setObject(null);
    setError(null);
    if (!value.object_id) return;
    api<{ name: string; fields: ObjectField[] }>(`/objects/${value.object_id}`).then(setObject, (e: unknown) => setError(humanMessage(e)));
  }, [value.object_id]);

  const fields = (object?.fields ?? []).filter((f) => !f.hidden && !f.confidential && f.type !== "file" && f.type !== "reference");
  const choices = fields.map((f) => ({ value: f.key, label: f.label }));
  const optional = [{ value: "", label: t("trigger.guests.none") }, ...choices];
  const renderValue = (c: FilterCondition, set: (v: unknown) => void, label: string) => {
    const field = fields.find((f) => f.key === c.field);
    const options =
      field?.type === "boolean"
        ? [{ value: "true", label: t("trigger.guests.yes") }, { value: "false", label: t("trigger.guests.no") }]
        : field?.options?.map((o) => (typeof o === "string" ? { value: o, label: o } : { value: o.key, label: o.label }));
    return options?.length ? (
      <ChoiceField label={label} choices={options} value={String(c.value ?? "")} onChange={(v) => set(field?.type === "boolean" ? v === "true" : v)} />
    ) : (
      <InputField label={label} value={String(c.value ?? "")} onChange={set} />
    );
  };
  const pick = (object_id: string) => onChange({ object_id, email_field: "", name_field: "", language_field: "", filters: { op: "and", items: [] }, prefill: {} });

  return (
    <>
      <div className="flex flex-wrap items-end gap-2">
        <PickerChoiceField label={t("trigger.guests.object")} source={OBJECTS} value={value.object_id || null} onChange={pick} currentLabel={object?.name} modalOnly noneLabel={t("trigger.guests.no_object")} />
        {value.object_id && <Button onClick={() => pick("")}>{t("trigger.guests.detach")}</Button>}
      </div>
      {error && <p className="text-xs text-danger">{error}</p>}
      {value.object_id && !object && !error && <ProgressIndicator active step={t("common.loading")} />}
      {object && (
        <>
          <div className="grid gap-3 sm:grid-cols-3">
            <div>
              <p className="pb-1 text-xs text-muted" aria-hidden>{t("trigger.guests.email_field")}</p>
              <ChoiceField modal label={t("trigger.guests.email_field")} choices={choices} value={value.email_field || null} onChange={(email_field) => onChange({ ...value, email_field })} />
            </div>
            <div>
              <p className="pb-1 text-xs text-muted" aria-hidden>{t("trigger.guests.name_field")}</p>
              <ChoiceField modal label={t("trigger.guests.name_field")} choices={optional} value={value.name_field} onChange={(name_field) => onChange({ ...value, name_field })} />
            </div>
            <div>
              <p className="pb-1 text-xs text-muted" aria-hidden>{t("trigger.guests.language_field")}</p>
              <ChoiceField modal label={t("trigger.guests.language_field")} choices={optional} value={value.language_field} onChange={(language_field) => onChange({ ...value, language_field })} />
            </div>
          </div>
          <FilterBuilder label={t("trigger.guests.filter")} fields={fields} value={value.filters} onChange={(filters) => onChange({ ...value, filters })} renderValue={renderValue} recentKey={value.object_id} />
          {formFields.length > 0 && (
            <table aria-label={t("trigger.guests.prefill")} className="w-full text-sm">
              <caption className="pb-1 text-left text-muted">{t("trigger.guests.prefill")}</caption>
              <thead>
                <tr className="text-left text-xs text-muted">
                  <th className="py-1 pr-2 font-normal">{t("trigger.guests.form_field")}</th>
                  <th className="py-1 font-normal">{t("trigger.guests.record_field")}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {formFields.map((f) => (
                  <tr key={f.key}>
                    <td className="py-1.5 pr-2 align-middle">{f.label}</td>
                    <td className="py-1.5">
                      <ChoiceField
                        modal
                        label={t("trigger.guests.prefill_for", { field: f.label })}
                        choices={optional}
                        value={value.prefill[f.key] ?? ""}
                        onChange={(source) => {
                          const prefill = { ...value.prefill, [f.key]: source };
                          if (!source) delete prefill[f.key];
                          onChange({ ...value, prefill });
                        }}
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </>
      )}
    </>
  );
}
