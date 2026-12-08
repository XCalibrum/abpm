// SPDX-License-Identifier: LicenseRef-ABPM
import { useT } from "@/shared/i18n";
import { initialValues } from "./formModel";
import { FormFill } from "./FormFill";
import { useObjectForm } from "./objectFormModel";

/** Formularz obiektu tak, jak zobaczy go uruchamiający proces (tylko podgląd, bez wpisywania). */
export function ObjectFormPreview({ objectId }: { objectId: string }) {
  const t = useT();
  const { form, error } = useObjectForm(objectId);
  if (error) return <p className="text-xs text-danger">{error}</p>;
  if (!form) return null;
  return (
    <fieldset disabled className="rounded-lg border border-border bg-surface p-3">
      <legend className="px-1 text-sm text-muted">{t("record.form")}</legend>
      <FormFill form={form} values={initialValues(form)} onChange={() => undefined} label={t("record.form")} />
    </fieldset>
  );
}
