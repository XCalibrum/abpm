// SPDX-License-Identifier: LicenseRef-ABPM
/** Wspólna logika list: strony, litera alfabetu i zapisane widoki (własne ustawienia listy). */
import { useCallback, useMemo, useState, useSyncExternalStore } from "react";
import { useLocation } from "react-router-dom";
import { setFilterUser } from "@/shared/filterState";
import { savedLocally } from "@/shared/saveStatus";

/** Rodzaje list: kafelki (mniej na stronie) i wiersze (zwarte, więcej na stronie). */
export type ListKind = "tiles" | "rows";
export const PAGE_SIZES: Record<ListKind, readonly number[]> = { tiles: [12, 24, 48, 96], rows: [25, 50, 100] };
export const DEFAULT_PAGE_SIZE: Record<ListKind, number> = { tiles: 24, rows: 50 };
export const OTHER_LETTER = "#";

const read = (key: string): string | null => {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
};
const write = (key: string, value: string) => {
  try {
    localStorage.setItem(key, value);
    savedLocally();
  } catch {
    /* pamięć przeglądarki niedostępna: ustawienie tylko do odświeżenia */
  }
};

/** Pierwsza litera nazwy bez ogonków i wielkości (Ł → L); cyfry i znaki → „#”. */
export function letterOf(name: string): string {
  const first = name.trim().normalize("NFD").replace(/\p{M}/gu, "").replace(/ł/g, "l").replace(/Ł/g, "L").charAt(0).toLocaleUpperCase("pl");
  return /^\p{L}$/u.test(first) ? first : OTHER_LETTER;
}

/** Litery, na które zaczynają się nazwy, z liczbą pozycji (alfabetycznie, „#” na końcu). */
export function letterCounts(names: string[]): [string, number][] {
  const counts = new Map<string, number>();
  for (const n of names) counts.set(letterOf(n), (counts.get(letterOf(n)) ?? 0) + 1);
  return [...counts.entries()].sort(([a], [b]) => (a === OTHER_LETTER ? 1 : b === OTHER_LETTER ? -1 : a.localeCompare(b, "pl")));
}

export const matchesLetter = (name: string, letter: string) => !letter || letterOf(name) === letter;

export const pageCount = (total: number, size: number) => Math.max(1, Math.ceil(total / size));
export const pageSlice = <T>(items: T[], page: number, size: number): T[] => items.slice((page - 1) * size, page * size);

/** Numery stron do pokazania: pierwsza, ostatnia i okolice bieżącej; `null` = przerwa. */
export function pageWindow(page: number, pages: number): (number | null)[] {
  const keep = new Set([1, pages, page - 1, page, page + 1].filter((p) => p >= 1 && p <= pages));
  const out: (number | null)[] = [];
  let prev = 0;
  for (const p of [...keep].sort((a, b) => a - b)) {
    if (p - prev > 1) out.push(null);
    out.push(p);
    prev = p;
  }
  return out;
}

/** Rozmiar strony zapamiętany w przeglądarce, wspólny dla list tego samego rodzaju. */
export function usePageSize(kind: ListKind = "tiles"): [number, (size: number) => void] {
  const [size, setSize] = useState(() => {
    const saved = Number(read(`abpm.list.page_size.${kind}`));
    return PAGE_SIZES[kind].includes(saved) ? saved : DEFAULT_PAGE_SIZE[kind];
  });
  const set = useCallback(
    (next: number) => {
      write(`abpm.list.page_size.${kind}`, String(next));
      setSize(next);
    },
    [kind],
  );
  return [size, set];
}

/** Zapisany widok listy: nazwa i ustawienia (szukanie, litera, zakres, sortowanie…). */
export interface SavedView<S> {
  id: string;
  name: string;
  state: S;
}

/** Własne widoki listy `key` w pamięci przeglądarki (każdy użytkownik ma swoje). */
export function useSavedViews<S>(key: string) {
  const storage = `abpm.views.${key}`;
  const load = (): SavedView<S>[] => {
    try {
      const raw = JSON.parse(read(storage) ?? "[]") as unknown;
      return Array.isArray(raw) ? (raw as SavedView<S>[]).filter((v) => v && typeof v.id === "string" && typeof v.name === "string") : [];
    } catch {
      return [];
    }
  };
  const [views, setViews] = useState<SavedView<S>[]>(load);
  const commit = (next: SavedView<S>[]) => {
    write(storage, JSON.stringify(next));
    setViews(next);
  };
  const save = (name: string, state: S, id?: string): SavedView<S> => {
    const view = { id: id ?? `v${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`, name: name.trim(), state };
    commit(id ? views.map((v) => (v.id === id ? view : v)) : [...views, view]);
    return view;
  };
  const remove = (id: string) => commit(views.filter((v) => v.id !== id));
  return { views, save, remove };
}

/** Sortowanie listy: kolumna i kierunek. */
export interface ListSort<K extends string> {
  key: K;
  dir: "asc" | "desc";
}

let sortUser = "";
const sortListeners = new Set<() => void>();
/** Kto korzysta z list (ustawia powłoka po `/me`): sortowanie każdy użytkownik ma własne. */
export function setListUser(userId: string | undefined) {
  sortUser = userId ?? "";
  setFilterUser(userId);
  sortListeners.forEach((cb) => cb());
}

/** Sortowanie listy `page` zapamiętane w przeglądarce, osobno dla każdego użytkownika i strony. */
export function useListSort<K extends string>(page: string, keys: readonly K[], fallback: ListSort<K>): [ListSort<K>, (sort: ListSort<K>) => void] {
  const storage = () => `abpm.list.sort.${sortUser}.${page}`;
  const raw = useSyncExternalStore(
    (cb) => {
      sortListeners.add(cb);
      return () => sortListeners.delete(cb);
    },
    () => read(storage()),
    () => null,
  );
  const [key, dir] = (raw ?? "").split(":");
  const sort = keys.includes(key as K) && (dir === "asc" || dir === "desc") ? { key: key as K, dir: dir as "asc" | "desc" } : fallback;
  const set = (next: ListSort<K>) => {
    write(storage(), `${next.key}:${next.dir}`);
    sortListeners.forEach((cb) => cb());
  };
  return [sort, set];
}

/** Sposób pokazania list z elementami: kafelki albo tabela. Wybór jest osobny dla każdej listy (ścieżki), zapamiętany w ciasteczku. */
export type ListView = "tiles" | "table";
const VIEW_COOKIE = "abpm_list_views";
const viewListeners = new Set<() => void>();
const readViews = (): Record<string, ListView> => {
  try {
    const hit = document.cookie.split("; ").find((c) => c.startsWith(`${VIEW_COOKIE}=`));
    const raw = hit ? (JSON.parse(decodeURIComponent(hit.slice(VIEW_COOKIE.length + 1))) as unknown) : {};
    return raw && typeof raw === "object" ? (raw as Record<string, ListView>) : {};
  } catch {
    return {};
  }
};
const writeViews = (views: Record<string, ListView>) => {
  try {
    document.cookie = `${VIEW_COOKIE}=${encodeURIComponent(JSON.stringify(views))}; path=/; max-age=31536000; SameSite=Lax`;
    savedLocally();
  } catch {
    /* ciasteczka niedostępne: wybór tylko do odświeżenia */
  }
};
export function useListView(): [ListView, (view: ListView) => void] {
  // ścieżka kanoniczna z routera (pasek adresu pokazuje zdanie), więc zapisane ustawienia zostają
  const path = useLocation().pathname;
  const view = useSyncExternalStore(
    (cb) => {
      viewListeners.add(cb);
      return () => viewListeners.delete(cb);
    },
    () => (readViews()[path] === "table" ? "table" : "tiles"),
    () => "tiles" as ListView,
  );
  const set = useCallback(
    (next: ListView) => {
      writeViews({ ...readViews(), [path]: next });
      viewListeners.forEach((cb) => cb());
    },
    [path],
  );
  return [view, set];
}

/** Kolumny tabeli, które można włączyć i ustawić w kolejności. Nazwa i akcje są zawsze. */
export const BASE_COLUMNS = ["description", "info", "created", "updated"] as const;

const columnListeners = new Set<() => void>();

/**
 * Widoczne kolumny tabeli listy (ścieżki) w kolejności, zapamiętane w przeglądarce osobno dla użytkownika.
 * `null` = domyślne (kolumny podstawowe). Ten sam stan czytają przycisk „Kolumny” i sama tabela.
 */
export function useListColumns(): [string[] | null, (columns: string[] | null) => void] {
  const path = useLocation().pathname;
  const storage = () => `abpm.list.columns.${sortUser}.${path}`;
  const raw = useSyncExternalStore(
    (cb) => {
      columnListeners.add(cb);
      sortListeners.add(cb);
      return () => {
        columnListeners.delete(cb);
        sortListeners.delete(cb);
      };
    },
    () => read(storage()),
    () => null,
  );
  const columns = useMemo(() => parseColumns(raw), [raw]);
  const set = useCallback(
    (next: string[] | null) => {
      write(`abpm.list.columns.${sortUser}.${path}`, JSON.stringify(next));
      columnListeners.forEach((cb) => cb());
    },
    [path],
  );
  return [columns, set];
}

function parseColumns(raw: string | null): string[] | null {
  try {
    const value = JSON.parse(raw ?? "null") as unknown;
    return Array.isArray(value) ? value.filter((x): x is string => typeof x === "string") : null;
  } catch {
    return null;
  }
}

/** Kolumny do pokazania: zapisane (bez nieznanych) albo domyślne. */
export function shownColumns(saved: string[] | null | undefined, extra: readonly { id: string }[] = []): string[] {
  if (!saved) return [...BASE_COLUMNS];
  const known = new Set<string>([...BASE_COLUMNS, ...extra.map((c) => c.id)]);
  return saved.filter((id, i) => known.has(id) && saved.indexOf(id) === i);
}
