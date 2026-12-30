// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useState } from "react";
import { ChoiceField, ProgressIndicator } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { readable, type ObjectField } from "./GuestSource";

interface FormField {
  key: string;
  label: string;
  type: string;
}

const NOT_INPUT = new Set(["spacer", "info", "image", "table", "file"]);

/** Które pola formularza usługi wypełnia rekord zalogowanego gościa. Wychodzą do niego tylko te pola. */
export function PrefillTable({ serviceId, objects, value, onChange }: { serviceId: string; objects: string[]; value: Record<string, string>; onChange: (next: Record<string, string>) => void }) {
  const t = useT();
  const [formFields, setFormFields] = useState<FormField[] | null>(null);
  const [fields, setFields] = useState<ObjectField[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const key = objects.join(",");

  useEffect(() => {
    api<{ config?: { form?: { sections: { fields: FormField[] }[] } } }>(`/trigger-services/${serviceId}`).then(
      (svc) => setFormFields((svc.config?.form?.sections ?? []).flatMap((s) => s.fields).filter((f) => !NOT_INPUT.has(f.type))),
      () => setFormFields([]),
    );
  }, [serviceId]);
  useEffect(() => {
    Promise.all(key.split(",").map((id) => api<{ fields: ObjectField[] }>(`/objects/${id}`))).then(
      (found) => setFields([...new Map(found.flatMap((o) => readable(o.fields)).map((f) => [f.key, f])).values()]),
      (e: unknown) => setError(humanMessage(e)),
    );
  }, [key]);

  if (error) return <p className="text-xs text-danger">{error}</p>;
  if (!formFields || !fields) return <ProgressIndicator active step={t("common.loading")} />;
  if (formFields.length === 0) return <p className="text-sm text-muted">{t("guests.prefill.no_form")}</p>;
  const optional = [{ value: "", label: t("guests.none") }, ...fields.map((f) => ({ value: f.key, label: f.label }))];
  return (
    <table aria-label={t("guests.prefill")} className="w-full text-sm">
      <thead>
        <tr className="text-left text-xs text-muted">
          <th className="py-1 pr-2 font-normal">{t("guests.form_field")}</th>
          <th className="py-1 font-normal">{t("guests.record_field")}</th>
        </tr>
      </thead>
      <tbody className="divide-y divide-border">
        {formFields.map((f) => (
          <tr key={f.key}>
            <td className="py-1.5 pr-2 align-middle">{f.label}</td>
            <td className="py-1.5">
              <ChoiceField
                modal
                label={t("guests.prefill_for", { field: f.label })}
                choices={optional}
                value={value[f.key] ?? ""}
                onChange={(source) => {
                  const next = { ...value, [f.key]: source };
                  if (!source) delete next[f.key];
                  onChange(next);
                }}
              />
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
