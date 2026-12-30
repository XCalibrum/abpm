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
}

export const EMPTY_SOURCE: Source = { object_id: "", email_field: "", name_field: "", language_field: "", filters: { op: "and", items: [] } };

export interface ObjectField {
  key: string;
  label: string;
  type: string;
  hidden?: boolean;
  confidential?: boolean;
  options?: (string | { key: string; label: string })[];
}

const OBJECTS: PickerSource<{ id: string; key: string; name: string }> = {
  path: "/objects",
  toItem: (o) => ({ id: o.id, label: o.name, detail: o.key }),
};

/** Pola, których wartości mogą trafić do gościa: widoczne, jawne, bez plików i odwołań. */
export const readable = (fields: ObjectField[]) => fields.filter((f) => !f.hidden && !f.confidential && f.type !== "file" && f.type !== "reference");

/** Grupa z rekordów: obiekt, którego rekordy są gośćmi, pole z adresem i filtr. */
export function GuestSource({ value, onChange }: { value: Source; onChange: (next: Source) => void }) {
  const t = useT();
  const [object, setObject] = useState<{ name: string; fields: ObjectField[] } | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setObject(null);
    setError(null);
    if (!value.object_id) return;
    api<{ name: string; fields: ObjectField[] }>(`/objects/${value.object_id}`).then(setObject, (e: unknown) => setError(humanMessage(e)));
  }, [value.object_id]);

  const fields = readable(object?.fields ?? []);
  const choices = fields.map((f) => ({ value: f.key, label: f.label }));
  const optional = [{ value: "", label: t("guests.none") }, ...choices];
  const renderValue = (c: FilterCondition, set: (v: unknown) => void, label: string) => {
    const field = fields.find((f) => f.key === c.field);
    const options =
      field?.type === "boolean"
        ? [{ value: "true", label: t("guests.yes") }, { value: "false", label: t("guests.no") }]
        : field?.options?.map((o) => (typeof o === "string" ? { value: o, label: o } : { value: o.key, label: o.label }));
    return options?.length ? (
      <ChoiceField label={label} choices={options} value={String(c.value ?? "")} onChange={(v) => set(field?.type === "boolean" ? v === "true" : v)} />
    ) : (
      <InputField label={label} value={String(c.value ?? "")} onChange={set} />
    );
  };
  const pick = (object_id: string) => onChange({ ...EMPTY_SOURCE, object_id });
  const choice = (key: "email_field" | "name_field" | "language_field", options: typeof choices) => (
    <div>
      <p className="pb-1 text-xs text-muted" aria-hidden>{t(`guests.${key}`)}</p>
      <ChoiceField modal label={t(`guests.${key}`)} choices={options} value={value[key] || (key === "email_field" ? null : "")} onChange={(v) => onChange({ ...value, [key]: v })} />
    </div>
  );

  return (
    <>
      <div className="flex flex-wrap items-end gap-2">
        <PickerChoiceField label={t("guests.object")} source={OBJECTS} value={value.object_id || null} onChange={pick} currentLabel={object?.name} modalOnly noneLabel={t("guests.no_object")} />
        {value.object_id && <Button onClick={() => pick("")}>{t("guests.detach")}</Button>}
      </div>
      {error && <p className="text-xs text-danger">{error}</p>}
      {value.object_id && !object && !error && <ProgressIndicator active step={t("common.loading")} />}
      {object && (
        <>
          <div className="grid gap-3 sm:grid-cols-3">
            {choice("email_field", choices)}
            {choice("name_field", optional)}
            {choice("language_field", optional)}
          </div>
          <FilterBuilder label={t("guests.filter")} fields={fields} value={value.filters} onChange={(filters) => onChange({ ...value, filters })} renderValue={renderValue} recentKey={value.object_id} />
        </>
      )}
    </>
  );
}
