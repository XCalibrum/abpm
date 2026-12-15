// SPDX-License-Identifier: LicenseRef-ABPM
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
