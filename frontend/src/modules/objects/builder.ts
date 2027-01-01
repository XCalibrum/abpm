// SPDX-License-Identifier: LicenseRef-ABPM
/** Przekład definicji obiektu (pola i sekcje) na model kreatora formularzy i z powrotem. */
import type { Form, FormField } from "@/modules/forms";
import { layoutOf, type ObjectSection } from "./layout";
import { WITH_OPTIONS, type ObjectField, type ObjectFieldType } from "./ObjectsPage";

export function toForm(fields: ObjectField[], sections: ObjectSection[] | null | undefined): Form {
  const laid = layoutOf(fields, sections);
  if (laid.length === 0) return { sections: [{ title: "", columns: 1, fields: [] }] };
  return { sections: laid.map((s, si) => ({ title: s.title, columns: s.columns, halign: s.halign, valign: s.valign, fields: [...(s.images ?? []).map((img, n): FormField => ({ key: `grafika_${si}_${n}`, label: img.alt ?? "", type: "image", required: false, help: "", options: [], image_id: img.image_id, crop: img.crop ?? null, width: img.width ?? 0 })), ...s.fields.map((f) => ({ ...f, help: "", saved: true }) as FormField)] })) };
}

/** Ustawienia list z podstron (kreator ich nie zmienia, ale nie może ich zgubić przy zapisie). */
function valueSettings(f: ObjectField, type: ObjectFieldType): Partial<ObjectField> {
  const list = type === "choice" || type === "multi";
  return {
    ...(type === "choice" && f.transitions ? { transitions: f.transitions } : {}),
    ...(list && f.controlled_by ? { controlled_by: f.controlled_by, dependency: f.dependency ?? {} } : {}),
    ...(type === "choice" && f.record_type ? { record_type: true, type_values: f.type_values ?? {}, default_type: f.default_type ?? "" } : {}),
  };
}

/**
 * Pola w kolejności płótna i układ sekcji. Pole przypisuje się do sekcji po nazwie, więc bez nazwy może zostać tylko
 * jedna sekcja: kolejne dostają nazwę domyślną. `keepKeys` (podgląd) zostawia tymczasowe klucze nowych pól.
 */
export function fromForm(form: Form, defaultTitle: (n: number) => string, keepKeys = false): { fields: ObjectField[]; sections: ObjectSection[] } {
  const used = new Set(form.sections.map((s) => s.title.trim()).filter(Boolean));
  let untitled = false;
  const sections: ObjectSection[] = form.sections.map((s, i) => {
    let title = s.title.trim();
    if (!title && untitled) {
      let n = i + 1;
      while (used.has(defaultTitle(n))) n += 1;
      title = defaultTitle(n);
      used.add(title);
    }
    untitled ||= !title;
    const images = s.fields.filter((f) => f.type === "image" && f.image_id).map((f) => ({ image_id: f.image_id ?? "", crop: f.crop ?? null, width: f.width ?? 0, alt: f.label.trim() }));
    return { title, columns: s.columns ?? 1, halign: s.halign ?? "left", valign: s.valign ?? "top", images };
  });
  const fields = form.sections.flatMap((s, i) =>
    s.fields.filter((f) => f.type !== "image").map((f): ObjectField => {
      const type = f.type as ObjectFieldType;
      return {
        key: f.saved || keepKeys ? f.key : (f.api_key ?? ""),
        label: f.label.trim(),
        type,
        required: f.required,
        unique: !!f.unique,
        filterable: !!f.filterable,
        options: WITH_OPTIONS.includes(type) ? f.options.filter((o) => o.label.trim()).map((o) => ({ key: o.key, label: o.label.trim() })) : [],
        ref_object: type === "reference" ? (f.ref_object ?? "") : "",
        section: sections[i]!.title,
        ...(f.confidential ? { confidential: true } : {}),
        ...((f as { column?: string }).column ? { column: (f as { column?: string }).column } : {}),
        ...(type === "date" && f.date_format && f.date_format !== "date" ? { date_format: f.date_format } : {}),
        ...valueSettings(f as unknown as ObjectField, type),
      };
    }),
  );
  // pusty nowy obiekt: bez sekcji, jak dotąd
  return { fields, sections: fields.length === 0 && sections.length === 1 && !sections[0]!.title && sections[0]!.images?.length === 0 ? [] : sections };
}
