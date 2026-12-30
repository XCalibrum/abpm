// SPDX-License-Identifier: LicenseRef-ABPM
/** Pola formularza (`forms.Form`) jako pola dla czatu na ekranie. Pliki, tabele, rekordy i osoby wybiera człowiek. */
import type { AssistantField } from "@/shared/assistantForm";
import type { Form } from "./formModel";

type Values = Record<string, unknown>;

export function formFields(form: Form, values: Values, onChange: (next: (all: Values) => Values) => void, secret: Set<string> = new Set()): AssistantField[] {
  const out: AssistantField[] = [];
  for (const field of form.sections.flatMap((s) => s.fields)) {
    if (!["text", "textarea", "number", "date", "boolean", "choice", "multi"].includes(field.type)) continue;
    const type = field.type === "boolean" ? "flag" : field.type === "choice" || field.type === "multi" || field.type === "number" ? field.type : field.type === "date" && (field.date_format ?? "date") === "date" ? "date" : "text";
    const value = values[field.key];
    out.push({
      key: field.key,
      label: field.label,
      type,
      value: value ?? (field.type === "boolean" ? false : field.type === "multi" ? [] : ""),
      set: (v: never) => onChange((all) => ({ ...all, [field.key]: v })),
      ...(field.type === "choice" || field.type === "multi" ? { options: field.options.map((o) => ({ value: o.key, label: o.label })) } : {}),
      required: field.required,
      secret: secret.has(field.key),
      ...(field.help ? { hint: field.help } : {}),
    });
  }
  return out;
}
