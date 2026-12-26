// SPDX-License-Identifier: LicenseRef-ABPM
import { conditionsOf, matchesFilter, type FilterGroup } from "@/modules/design_system/filterExpr";
import type { HAlign, VAlign } from "@/modules/forms";
import type { ObjectField } from "./ObjectsPage";

export type SectionColumns = 1 | 2 | 3 | 4;
export const MAX_SECTION_COLUMNS = 4;

/** Sekcja układu obiektu: nagłówek i liczba kolumn (zapisywane w definicji obiektu jako `sections`). */
/** Grafika sekcji: zdjęcie z biblioteki nad polami (kadr w ułamkach oryginału, szerokość w px, 0 = pełna). */
export interface SectionImage {
  image_id: string;
  crop?: { x: number; y: number; w: number; h: number } | null;
  width?: number;
  alt?: string;
}

export interface ObjectSection {
  title: string;
  columns: SectionColumns;
  halign?: HAlign;
  valign?: VAlign;
  images?: SectionImage[];
}

export interface LaidSection<F extends { section?: string } = ObjectField> extends ObjectSection {
  fields: F[];
}

const clamp = (n: number | undefined): SectionColumns => Math.max(1, Math.min(MAX_SECTION_COLUMNS, Math.round(n ?? 1))) as SectionColumns;

/**
 * Układ pól: sekcje zapisane w obiekcie (także puste) w ich kolejności, a sekcje znane tylko z pól dochodzą
 * za nimi w kolejności pierwszego pola (pola bez sekcji na końcu). Kolejność pól w sekcji = kolejność w definicji.
 */
export function layoutOf<F extends { section?: string }>(fields: F[], sections: { title: string; columns?: number; halign?: HAlign; valign?: VAlign; images?: SectionImage[] }[] | null | undefined): LaidSection<F>[] {
  const out: LaidSection<F>[] = [];
  const seen = new Set<string>();
  for (const s of sections ?? []) {
    if (seen.has(s.title)) continue;
    seen.add(s.title);
    out.push({ title: s.title, columns: clamp(s.columns), halign: s.halign, valign: s.valign, images: s.images ?? [], fields: [] });
  }
  const extra = [...new Set(fields.map((f) => f.section ?? ""))].filter((t) => !seen.has(t)).sort((a, b) => (a === "" ? 1 : b === "" ? -1 : 0));
  for (const title of extra) out.push({ title, columns: 1, fields: [] });
  for (const f of fields) out.find((s) => s.title === (f.section ?? ""))?.fields.push(f);
  return out;
}

/** Sekcja nazwanego układu rekordu: nagłówek, liczba kolumn i pola w kolejności. */
export interface LayoutSection {
  title: string;
  columns: number;
  fields: string[];
  halign?: HAlign;
  valign?: VAlign;
  images?: SectionImage[];
}
/** Nazwany układ widoku rekordu (`ObjectSpec.layouts`): jeden może być domyślny zamiast układu z pól. */
export interface RecordLayout {
  key: string;
  name: string;
  default: boolean;
  sections: LayoutSection[];
  /** warunek pokazania układu na polach rekordu, pusty = układ nie włącza się sam */
  when?: FilterGroup;
}

/**
 * Pola i sekcje formularza rekordu według nazwanego układu: pola w kolejności układu z sekcją układu. Wymagane pola spoza
 * układu dochodzą na końcu (`keepRequired`), żeby rekord dało się zapisać. Bez układu wynik jest bez zmian.
 */
export function withLayout<F extends { key: string; section?: string; required?: boolean }>(fields: F[], sections: ObjectSection[] | null | undefined, layout: RecordLayout | null | undefined, keepRequired = true): { fields: F[]; sections: ObjectSection[] | null | undefined } {
  if (!layout) return { fields, sections };
  const byKey = new Map(fields.map((f) => [f.key, f]));
  const used = new Set<string>();
  const out: F[] = [];
  const secs: ObjectSection[] = [];
  const titles = new Set<string>();
  layout.sections.forEach((s) => {
    let title = s.title;
    for (let n = 2; titles.has(title); n += 1) title = `${s.title || "·"} ${n}`.trim();
    titles.add(title);
    secs.push({ title, columns: clamp(s.columns), halign: s.halign, valign: s.valign, images: s.images });
    for (const k of s.fields) {
      const f = byKey.get(k);
      if (f && !used.has(k)) {
        used.add(k);
        out.push({ ...f, section: title });
      }
    }
  });
  const rest = keepRequired ? fields.filter((f) => f.required && !used.has(f.key)) : [];
  if (rest.length) {
    let title = "";
    for (let n = 2; titles.has(title); n += 1) title = "·".repeat(n);
    secs.push({ title, columns: 2 });
    out.push(...rest.map((f) => ({ ...f, section: title })));
  }
  return { fields: out, sections: secs };
}

/**
 * Układ dla rekordu o wartościach `values`: pierwszy, którego niepusty warunek pasuje, a bez takiego domyślny
 * (`null` = układ z pól). Te same zasady co `layout_sections` po stronie serwera.
 */
export function pickLayout(layouts: RecordLayout[] | null | undefined, values: Record<string, unknown>, fields: { key: string; type: string }[]): RecordLayout | null {
  const data: Record<string, unknown> = {};
  for (const f of fields) {
    const v = values[f.key];
    if (f.type === "boolean") data[f.key] = v === true || v === "true";
    else if (v !== "" && v !== undefined && v !== null) data[f.key] = f.type === "number" && !Number.isNaN(Number(v)) ? Number(v) : v;
  }
  const known = new Set(fields.map((f) => f.key));
  const found = (layouts ?? []).find((l) => !!l.when?.items.length && conditionsOf(l.when).every((c) => known.has(c.field)) && matchesFilter(l.when, data));
  return found ?? (layouts ?? []).find((l) => l.default) ?? null;
}
