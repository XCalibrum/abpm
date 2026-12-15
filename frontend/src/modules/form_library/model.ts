// SPDX-License-Identifier: LicenseRef-ABPM
/** Szablon to formularz z danymi: typy z API i przenoszenie danych do formularza zadania. */

import { allFields, resolveOptions, type FieldType, type Form, type FormField, type Values } from "@/modules/forms";

/** Rodzaje pól, których wartość szablon przechowuje (jak `form_library.STORABLE` na serwerze). */
export const STORABLE: FieldType[] = ["text", "textarea", "number", "date", "boolean", "choice", "multi"];
/** Paleta kreatora szablonu: pola danych i układ. */
export const PALETTE: FieldType[] = [...STORABLE, "spacer", "info", "image"];

export interface TemplateSummary {
  id: string;
  name: string;
  description: string;
  visibility: "private" | "public";
  folder_id: string | null;
  can_edit: boolean;
  field_count: number;
  filled: number;
  /** tylko przy dopasowaniu do zadania: ile pól szablon wypełni */
  matches?: number;
  updated_at: string;
}

export interface Template {
  id: string;
  name: string;
  description: string;
  visibility: "private" | "public";
  folder_id: string | null;
  can_edit: boolean;
  form: Form;
  values: Values;
}

const storable = (f: FormField) => STORABLE.includes(f.type);
const present = (v: unknown) => v !== undefined && v !== null && v !== "" && !(Array.isArray(v) && v.length === 0);

/** Pola zadania, które można wypełnić z szablonu i zapisać do szablonu. */
export const fillable = (form: Form) => allFields(form).filter((f) => storable(f) && f.editable !== false);

/** Zapytanie o szablony pasujące do formularza: `klucz:rodzaj,…`. */
export const fitsOf = (form: Form) => fillable(form).map((f) => `${f.key}:${f.type}`).join(",");

/** Wartość wyboru bez opcji, których pole nie ma (np. po zmianie etykiety opcji). Inne rodzaje bez zmian. */
function known(f: FormField, value: unknown): unknown {
  if (f.type !== "choice" && f.type !== "multi") return value;
  const keys = new Set(resolveOptions(f.options).map((o) => o.key));
  if (f.type === "choice") return keys.has(String(value)) ? value : "";
  return (Array.isArray(value) ? value : []).filter((v) => keys.has(String(v)));
}

/** Wpisane wartości pól, które szablon potrafi przechować. */
export function templateValues(form: Form, values: Values): Values {
  return Object.fromEntries(
    fillable(form).flatMap((f) => {
      const value = present(values[f.key]) ? known(f, values[f.key]) : undefined;
      return present(value) ? [[f.key, value]] : [];
    }),
  );
}

/** Wartości po zmianie pól: zostają tylko te, których pole nadal istnieje i ma ten sam rodzaj. */
export function keptValues(before: Form, after: Form, values: Values): Values {
  const types = new Map(allFields(after).map((f) => [f.key, f.type]));
  const gone = new Set(allFields(before).filter((f) => types.get(f.key) !== f.type).map((f) => f.key));
  return Object.fromEntries(Object.entries(values).filter(([key]) => !gone.has(key)));
}

/** Nowe wartości formularza po wyborze szablonu: pole o tym samym kluczu i rodzaju. Reszta zostaje bez zmian. */
export function applyTemplate(form: Form, values: Values, template: Pick<Template, "form" | "values">): { values: Values; filled: number } {
  const theirs = new Map(allFields(template.form).map((f) => [f.key, f.type ?? "text"]));
  const out: Values = { ...values };
  let filled = 0;
  for (const f of fillable(form)) {
    let value = template.values[f.key];
    if (theirs.get(f.key) !== f.type || !present(value)) continue;
    const known = new Set(f.options.map((o) => o.key));
    if (f.type === "choice" && !known.has(String(value))) continue;
    if (f.type === "multi") {
      value = (Array.isArray(value) ? value : []).filter((v) => known.has(String(v)));
      if (!present(value)) continue;
    }
    out[f.key] = value;
    filled += 1;
  }
  return { values: out, filled };
}

/** Po `cleanForm` nowe pola dostają klucz z etykiety: dane idą za polem (ta sama kolejność pól). */
export function rekey(before: Form, after: Form, values: Values): Values {
  const next = allFields(after);
  return Object.fromEntries(
    allFields(before).flatMap((f, i) => {
      const key = next[i]?.key;
      return key && storable(f) && present(values[f.key]) ? [[key, values[f.key]]] : [];
    }),
  );
}
