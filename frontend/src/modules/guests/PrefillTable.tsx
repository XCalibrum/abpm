// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useState } from "react";
import { ChoiceField, ProgressIndicator } from "@/modules/design_system";
import { api } from "@/shared/api";
import { useT } from "@/shared/i18n";

interface FormField {
  key: string;
  label: string;
  type: string;
}

const NOT_INPUT = new Set(["spacer", "info", "image", "table", "file"]);
/** Dane gościa z katalogu, którymi można wypełnić pole. */
const GUEST_DATA = ["name", "email", "language"] as const;

/** Które pola formularza usługi wypełniają dane zalogowanego gościa. */
export function PrefillTable({ serviceId, value, onChange }: { serviceId: string; value: Record<string, string>; onChange: (next: Record<string, string>) => void }) {
  const t = useT();
  const [formFields, setFormFields] = useState<FormField[] | null>(null);

  useEffect(() => {
    api<{ config?: { form?: { sections: { fields: FormField[] }[] } } }>(`/trigger-services/${serviceId}`).then(
      (svc) => setFormFields((svc.config?.form?.sections ?? []).flatMap((s) => s.fields).filter((f) => !NOT_INPUT.has(f.type))),
      () => setFormFields([]),
    );
  }, [serviceId]);

  if (!formFields) return <ProgressIndicator active step={t("common.loading")} />;
  if (formFields.length === 0) return <p className="text-sm text-muted">{t("guests.prefill.no_form")}</p>;
  const choices = [{ value: "", label: t("guests.none") }, ...GUEST_DATA.map((key) => ({ value: key, label: t(`guests.data_${key}`) }))];
  return (
    <table aria-label={t("guests.prefill")} className="w-full text-sm">
      <thead>
        <tr className="text-left text-xs text-muted">
          <th className="py-1 pr-2 font-normal">{t("guests.form_field")}</th>
          <th className="py-1 font-normal">{t("guests.guest_data")}</th>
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
                choices={choices}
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
