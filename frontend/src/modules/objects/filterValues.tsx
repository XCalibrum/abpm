// SPDX-License-Identifier: LicenseRef-ABPM
/** Wartości w filtrze rekordów dobrane do typu pola: opcje i odwołania z listy, tak/nie, data i liczba. */
import { ChoiceField, InputField, Segmented, type FilterValueEditor } from "@/modules/design_system";
import { useT } from "@/shared/i18n";
import type { ObjectField } from "./ObjectsPage";
import { useRefOptions } from "./RecordFields";

export function useFilterValues(fields: ObjectField[]): { renderValue: FilterValueEditor; valueText: (v: unknown) => string } {
  const t = useT();
  const refOptions = useRefOptions(fields);
  const optionsOf = (f: ObjectField) => (f.type === "reference" ? (refOptions[f.key] ?? []) : f.options);
  const renderValue: FilterValueEditor = (c, set, label) => {
    const field = fields.find((f) => f.key === c.field);
    const value = String(c.value ?? "");
    if (field?.type === "boolean")
      return (
        <Segmented<string>
          label={label}
          value={value}
          onChange={(v) => set(v === "true")}
          options={[
            { value: "true", label: t("obj.bool.yes") },
            { value: "false", label: t("obj.bool.no") },
          ]}
        />
      );
    // „zawiera” to fragment tekstu, więc wpisuje się go ręcznie
    if (field && c.op !== "contains" && ["choice", "multi", "reference"].includes(field.type))
      return <ChoiceField label={label} value={value || null} onChange={set} choices={optionsOf(field).map((o) => ({ value: o.key, label: o.label }))} />;
    const type = field?.type === "date" ? "date" : field?.type === "number" ? "number" : "text";
    return <InputField label={label} type={type} value={value} onChange={set} />;
  };
  // podsumowanie filtra: etykiety zamiast kluczy opcji i identyfikatorów rekordów
  const valueText = (v: unknown) => {
    if (typeof v === "boolean") return t(v ? "obj.bool.yes" : "obj.bool.no");
    return fields.flatMap(optionsOf).find((o) => o.key === v)?.label ?? String(v ?? "");
  };
  return { renderValue, valueText };
}
