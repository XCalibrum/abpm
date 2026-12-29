// SPDX-License-Identifier: LicenseRef-ABPM
/** Układ formularza na stronie: przekład zapisu komponentu na model kreatora i z powrotem, start od obiektu i szablonu. */
import { allFields, type Form, type FormField } from "@/modules/forms";
import { toForm } from "@/modules/objects/builder";
import type { ObjectSection, RecordLayout } from "@/modules/objects/layout";
import type { ObjectField } from "@/modules/objects/ObjectsPage";
import type { Component, FormSectionCfg } from "./pagesApi";

export interface DesignObject {
  fields: ObjectField[];
  sections?: ObjectSection[] | null;
  layouts?: RecordLayout[];
}

/** Pole na płótnie: `own_label` to etykieta wpisana na stronie, `label` to to, co widać (własna albo z obiektu). */
export type DesignField = FormField & { own_label?: string };

export const fieldsOf = (fields: ObjectField[]): FormField[] => toForm(fields, null).sections.flatMap((s) => s.fields);

export function designOf(sections: FormSectionCfg[], fields: ObjectField[]): Form {
  const byKey = new Map(fieldsOf(fields).map((f) => [f.key, f]));
  const list: FormSectionCfg[] = sections.length ? sections : [{ title: "", columns: 2, halign: "left", valign: "top", images: [], fields: [] }];
  return {
    sections: list.map((s, si) => ({
      title: s.title,
      columns: s.columns,
      halign: s.halign,
      valign: s.valign,
      fields: [
        ...s.images.map((img, n): FormField => ({ key: `grafika_${si}_${n}`, label: img.alt ?? "", type: "image", required: false, help: "", options: [], image_id: img.image_id, crop: img.crop ?? null, width: img.width ?? 0 })),
        ...s.fields.flatMap((item): DesignField[] => {
          const f = byKey.get(item.key);
          return f ? [{ ...f, label: item.label || f.label, own_label: item.label, help: item.help }] : [];
        }),
      ],
    })),
  };
}

export function sectionsOf(form: Form): FormSectionCfg[] {
  return form.sections.map((s) => ({
    title: s.title,
    columns: s.columns ?? 1,
    halign: s.halign ?? "left",
    valign: s.valign ?? "top",
    images: s.fields.filter((f) => f.type === "image" && f.image_id).map((f) => ({ image_id: f.image_id ?? "", crop: f.crop ?? null, width: f.width ?? 0, alt: f.label.trim() })),
    fields: (s.fields as DesignField[]).filter((f) => f.type !== "image").map((f) => ({ key: f.key, label: (f.own_label ?? "").trim(), help: (f.help ?? "").trim() })),
  }));
}

/** Układ, który formularz ma, dopóki nie dostanie własnego (te same zasady co `form_layout` na serwerze). */
export function startSections(object: DesignObject, c: Pick<Component, "layout" | "columns">): FormSectionCfg[] {
  const layouts = object.layouts ?? [];
  const named = c.layout ? layouts.find((l) => l.key === c.layout) : c.columns.length ? undefined : layouts.find((l) => l.default);
  if (named)
    return named.sections.map((s) => ({
      title: s.title,
      columns: s.columns as FormSectionCfg["columns"],
      halign: s.halign ?? "left",
      valign: s.valign ?? "top",
      images: s.images ?? [],
      fields: s.fields.filter((k) => object.fields.some((f) => f.key === k)).map((key) => ({ key, label: "", help: "" })),
    }));
  const chosen = c.columns.length ? c.columns.flatMap((k) => object.fields.filter((f) => f.key === k)) : object.fields.filter((f) => !f.confidential);
  return sectionsOf(designed(chosen, object.sections));
}

/** Układ pól obiektu bez pustych sekcji (sekcje z grafiką zostają). */
function designed(fields: ObjectField[], sections: ObjectSection[] | null | undefined): Form {
  const form = toForm(fields, sections);
  const used = form.sections.filter((s) => s.fields.length > 0);
  return { sections: used.length ? used : [{ title: "", columns: 2, fields: [] }] };
}

const TEXT = ["text", "textarea"];
const sameKind = (a: string, b: string) => a === b || (TEXT.includes(a) && TEXT.includes(b));
const norm = (s: string) => s.trim().toLocaleLowerCase();

/** Sekcje z szablonu z biblioteki: pole szablonu trafia na pole obiektu o tym samym kluczu albo nazwie i rodzaju. */
export function fromTemplate(template: Form, fields: ObjectField[]): { sections: FormSectionCfg[]; matched: number; total: number } {
  const used = new Set<string>();
  const match = (f: FormField) => {
    const free = fields.filter((x) => !used.has(x.key) && sameKind(x.type, f.type ?? "text"));
    const found = free.find((x) => x.key === f.key) ?? free.find((x) => norm(x.label) === norm(f.label));
    if (found) used.add(found.key);
    return found;
  };
  const sections = sectionsOf(template).map((s, i) => ({
    ...s,
    fields: (template.sections[i]?.fields ?? []).flatMap((f) => {
      if (["image", "spacer", "info"].includes(f.type ?? "")) return [];
      const found = match(f);
      return found ? [{ key: found.key, label: f.label.trim() === found.label ? "" : f.label.trim(), help: (f.help ?? "").trim() }] : [];
    }),
  }));
  const total = allFields(template).filter((f) => !["image", "spacer", "info"].includes(f.type ?? "")).length;
  return { sections: sections.filter((s) => s.fields.length > 0 || s.images.length > 0), matched: used.size, total };
}
