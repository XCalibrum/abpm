// SPDX-License-Identifier: LicenseRef-ABPM
import type { Component } from "./pagesApi";

export interface Cell {
  c: Component;
  /** pozycja komponentu na płaskiej liście strony */
  i: number;
}

/** Sekcja ze swoimi komponentami rozłożonymi w kolumnach. Przed pierwszą sekcją jest grupa bez nagłówka i z jedną kolumną. */
export interface Group {
  header: Component | null;
  /** pozycja nagłówka na liście (-1 dla grupy bez nagłówka) */
  headerIndex: number;
  cols: number;
  columns: Cell[][];
  /** pozycja na liście tuż za ostatnim komponentem grupy: tu trafia dodawany komponent */
  end: number;
}

/**
 * Płaska lista komponentów jako sekcje z kolumnami: sekcja obejmuje kolejne komponenty do następnej sekcji, a o kolumnie
 * decyduje `column` komponentu (przycinane do liczby kolumn). Komponenty jednej kolumny układają się w kolejności listy.
 */
export function groupsOf(components: Component[]): Group[] {
  const groups: Group[] = [];
  let cur: Group = { header: null, headerIndex: -1, cols: 1, columns: [[]], end: 0 };
  const flush = () => {
    if (cur.header || cur.columns.some((col) => col.length > 0)) groups.push(cur);
  };
  components.forEach((c, i) => {
    if (c.type === "section") {
      flush();
      // sekcja bez tytułu to znacznik: zamyka poprzednią sekcję, a dalsze komponenty są znów bez sekcji
      if (!c.title) {
        cur = { header: null, headerIndex: i, cols: 1, columns: [[]], end: i + 1 };
        return;
      }
      const cols = Math.max(1, Math.min(4, c.layout_columns || 2));
      cur = { header: c, headerIndex: i, cols, columns: Array.from({ length: cols }, () => []), end: i + 1 };
      return;
    }
    cur.columns[Math.min(c.column || 0, cur.cols - 1)]?.push({ c, i });
    cur.end = i + 1;
  });
  flush();
  return groups;
}

// Klasy muszą być pełnymi literałami dla Tailwinda. Na telefonie jedna kolumna, od `md` dwie, od `lg` pełna liczba kolumn sekcji.
export const COLUMNS_CLASS: Record<number, string> = {
  1: "grid-cols-1",
  2: "grid-cols-1 md:grid-cols-2",
  3: "grid-cols-1 md:grid-cols-2 lg:grid-cols-3",
  4: "grid-cols-1 md:grid-cols-2 lg:grid-cols-4",
};

/** Przenosi (albo wstawia) komponent na pozycję `target` listy i ustawia mu kolumnę. `from` = null wstawia nowy komponent. */
export function place(list: Component[], moved: Component, from: number | null, target: number, column: number): Component[] {
  const without = from === null ? [...list] : list.filter((_, i) => i !== from);
  const at = from !== null && target > from ? target - 1 : target;
  without.splice(Math.max(0, Math.min(without.length, at)), 0, { ...moved, column });
  return without;
}

/** Przenosi całą sekcję (nagłówek i jej komponenty) przed sekcję zaczynającą się na `beforeIndex` albo na koniec strony. */
export function moveGroup(list: Component[], from: Group, beforeIndex: number | null): Component[] {
  if (from.headerIndex < 0) return list;
  const block = list.slice(from.headerIndex, from.end);
  const rest = [...list.slice(0, from.headerIndex), ...list.slice(from.end)];
  // `beforeIndex` liczy się na pełnej liście, więc po wycięciu bloku przesuwa się o jego długość
  const at = beforeIndex === null ? rest.length : beforeIndex > from.headerIndex ? beforeIndex - block.length : beforeIndex;
  if (beforeIndex !== null && at === from.headerIndex) return list;
  rest.splice(at, 0, ...block);
  return rest;
}

/** Znacznik „bez sekcji”: sekcja bez tytułu, po której komponenty nie należą do żadnej sekcji. */
export function plainMarker(list: Component[], make: (type: "section", all: Component[]) => Component): Component {
  return { ...make("section", list), title: "", layout_columns: 1 };
}

/**
 * Wstawia blok sekcji przed grupę komponentów bez sekcji z początku strony. Taka grupa nie ma znacznika, więc dostaje
 * go najpierw, inaczej sekcja wstawiona na początek wchłonęłaby te komponenty.
 */
export function beforeLeading(list: Component[], marker: Component, block: Component[], from: Group | null): Component[] {
  const marked = [marker, ...list];
  if (!from) return [...block, ...marked];
  return moveGroup(marked, { ...from, headerIndex: from.headerIndex + 1, end: from.end + 1 }, 0);
}

/**
 * Usuwa zbędne znaczniki „bez sekcji”: takie, za którymi nie ma żadnego komponentu, i takie, przed którymi też jest
 * część bez sekcji (np. na początku strony), żeby dwie części bez sekcji obok siebie złączyły się w jedną.
 */
export function tidy(list: Component[]): Component[] {
  const out: Component[] = [];
  let inSection = false;
  list.forEach((c, i) => {
    if (c.type === "section" && !c.title) {
      const next = list[i + 1];
      if (!inSection || next === undefined || next.type === "section") return;
      inSection = false;
    } else if (c.type === "section") inSection = true;
    out.push(c);
  });
  return out;
}

/** Kopia komponentu z nowym unikalnym identyfikatorem, tuż za oryginałem. */
export function duplicate(list: Component[], index: number): Component[] {
  const src = list[index];
  if (!src) return list;
  let n = 2;
  while (list.some((c) => c.id === `${src.id}_${n}`)) n += 1;
  const copy: Component = { ...src, id: `${src.id}_${n}`, title: src.title ? `${src.title} (kopia)` : src.title, filters: structuredClone(src.filters), related: src.related.map((r) => ({ ...r })) };
  return [...list.slice(0, index + 1), copy, ...list.slice(index + 1)];
}
