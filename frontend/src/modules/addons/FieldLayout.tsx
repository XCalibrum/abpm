// SPDX-License-Identifier: LicenseRef-ABPM
import { FormBuilder, type FieldType, type Form, type FormField } from "@/modules/forms";

/** Pole, które dodatek daje rozłożyć. */
export interface LayoutField {
  key: string;
  label: string;
  type: FieldType;
  required?: boolean;
}

export interface LayoutSection {
  title: string;
  columns: 1 | 2 | 3 | 4;
  /** klucze pól w kolejności wyświetlania */
  fields: string[];
}

/**
 * Układ gotowych pól w sekcjach dla dodatków: ten sam kreator co układ rekordu (paleta, kolumny, przeciąganie), bez
 * zmiany definicji pól. Dodatek trzyma same sekcje z kluczami i sam rysuje wynik.
 */
export function FieldLayout({ fields, sections, onChange }: { fields: LayoutField[]; sections: LayoutSection[]; onChange: (sections: LayoutSection[]) => void }) {
  const all = fields.map((f) => ({ ...f, required: !!f.required, help: "", options: [] }) as unknown as FormField);
  const byKey = new Map(all.map((f) => [f.key, f]));
  // bez sekcji pola stoją w jednej, w dwóch kolumnach, i od niej zaczyna się układanie
  const start: LayoutSection[] = sections.length ? sections : [{ title: "", columns: 2, fields: fields.map((f) => f.key) }];
  const form: Form = { sections: start.map((s) => ({ title: s.title, columns: s.columns, fields: s.fields.flatMap((key) => byKey.get(key) ?? []) })) };
  const change = (next: Form) => onChange(next.sections.map((s) => ({ title: s.title, columns: s.columns ?? 2, fields: s.fields.map((f) => f.key) })));
  return <FormBuilder form={form} onChange={change} editOnly layout={{ fields: all, preview: () => null, plain: true }} />;
}
