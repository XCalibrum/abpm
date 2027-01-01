// SPDX-License-Identifier: LicenseRef-ABPM

type Row = Record<string, unknown>;
const isObject = (v: unknown): v is Row => typeof v === "object" && v !== null && !Array.isArray(v) && !("$file" in v);

const MAX_DEPTH = 5;
const MAX_LISTS = 20;

/** Listy obiektów w danych kroku ze ścieżką, np. wiersze zapytania `rows`. Opis kolumn bazy (`columns`) to nie dane. */
export function listsIn(data: unknown): { path: string; rows: Row[] }[] {
  const out: { path: string; rows: Row[] }[] = [];
  const walk = (v: unknown, path: string[], depth: number) => {
    if (depth > MAX_DEPTH || out.length >= MAX_LISTS) return;
    if (Array.isArray(v)) {
      if (v.length > 0 && v.every(isObject)) out.push({ path: path.join("."), rows: v });
      return;
    }
    if (!isObject(v)) return;
    const query = Array.isArray(v.rows) && Array.isArray(v.columns) && typeof v.row_count === "number";
    for (const [k, x] of Object.entries(v)) if (!k.includes(".") && !(query && k === "columns")) walk(x, [...path, k], depth + 1);
  };
  walk(data, [], 0);
  return out;
}

/** Kolumny wierszy: klucze z pierwszych wierszy, a dla zagnieżdżonych obiektów ścieżki `a.b`. */
export function rowKeys(rows: Row[]): string[] {
  const keys = new Set<string>();
  const add = (v: Row, prefix: string, depth: number) => {
    for (const [k, x] of Object.entries(v)) {
      if (isObject(x) && depth < 3) add(x, `${prefix}${k}.`, depth + 1);
      else keys.add(prefix + k);
    }
  };
  for (const r of rows.slice(0, 20)) add(r, "", 0);
  return [...keys];
}
