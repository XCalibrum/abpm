// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Filtry list zapamiętane w ciasteczku `abpm_filters`, osobno dla użytkownika i ekranu (ścieżki): po powrocie na
 * ekran są takie same. Ciasteczko idzie z każdym żądaniem, więc ma limit: przy przepełnieniu wypadają ekrany
 * zmieniane najdawniej (do odświeżenia strony pamięta je jeszcze sama aplikacja).
 */
import { useCallback, useMemo, useRef, useSyncExternalStore, type Dispatch, type SetStateAction } from "react";
import { useLocation } from "react-router-dom";

const COOKIE = "abpm_filters";
const MAX_AGE = 60 * 60 * 24 * 365;
export const FILTER_COOKIE_LIMIT = 3500;

type Store = Record<string, Record<string, unknown>>;

let user = "";
/** wartości z tej wizyty (JSON albo `null` = domyślna): ważniejsze niż ciasteczko */
const memory = new Map<string, string | null>();
const listeners = new Set<() => void>();
const notify = () => listeners.forEach((cb) => cb());
/** ekrany z chwilowo zawieszonymi filtrami (ścieżka → wartości wpisane w tym czasie, nigdzie niezapisywane) */
const suspended = new Map<string, Map<string, string>>();

/** Ekran `path` pokazuje się bez zapamiętanych filtrów. Zmiany z tego czasu przepadają po `resumeFilters`. */
export function suspendFilters(path: string): void {
  suspended.set(path, new Map());
  notify();
}

export function resumeFilters(path: string): void {
  if (suspended.delete(path)) notify();
}

function readStore(): Store {
  try {
    const hit = document.cookie.split("; ").find((c) => c.startsWith(`${COOKIE}=`));
    const raw = hit ? (JSON.parse(decodeURIComponent(hit.slice(COOKIE.length + 1))) as unknown) : null;
    return raw && typeof raw === "object" ? (raw as Store) : {};
  } catch {
    return {};
  }
}

function writeStore(store: Store): void {
  const pages = Object.keys(store);
  let encoded = encodeURIComponent(JSON.stringify(store));
  while (encoded.length > FILTER_COOKIE_LIMIT && pages.length) {
    delete store[pages.shift()!];
    encoded = encodeURIComponent(JSON.stringify(store));
  }
  try {
    document.cookie = `${COOKIE}=${encoded}; path=/; max-age=${pages.length ? MAX_AGE : 0}; SameSite=Lax`;
  } catch {
    /* ciasteczka zablokowane: filtry tylko na tę wizytę */
  }
}

/** Kto korzysta z list (ustawiane razem z `setListUser`). */
export function setFilterUser(userId: string | undefined): void {
  user = (userId ?? "").slice(0, 8);
  notify();
}

/** Czyści pamięć i ciasteczko (testy). */
export function resetFilterState(): void {
  memory.clear();
  suspended.clear();
  user = "";
  document.cookie = `${COOKIE}=; path=/; max-age=0`;
}

function snapshot(page: string, name: string): string | null {
  const temporary = suspended.get(page.slice(page.indexOf("|") + 1));
  if (temporary) return temporary.get(name) ?? null;
  const key = `${page}\n${name}`;
  if (memory.has(key)) return memory.get(key)!;
  const value = readStore()[page]?.[name];
  return value === undefined ? null : JSON.stringify(value);
}

function save(page: string, name: string, json: string | null): void {
  const temporary = suspended.get(page.slice(page.indexOf("|") + 1));
  if (temporary) {
    if (json === null) temporary.delete(name);
    else temporary.set(name, json);
    return notify();
  }
  memory.set(`${page}\n${name}`, json);
  const store = readStore();
  const entry = { ...store[page] };
  if (json === null) delete entry[name];
  else entry[name] = JSON.parse(json) as unknown;
  // ostatnio zmieniony ekran na koniec kolejki
  delete store[page];
  if (Object.keys(entry).length) store[page] = entry;
  writeStore(store);
  notify();
}

const kindOf = (v: unknown) => (Array.isArray(v) ? "array" : v === null ? "null" : typeof v);

/** Zapisana wartość, o ile pasuje rodzajem do domyślnej (stary zapis po zmianie ekranu nie psuje widoku). */
function parse<T>(json: string | null, initial: T): T {
  if (json === null) return initial;
  try {
    const value = JSON.parse(json) as unknown;
    return initial === null || kindOf(value) === kindOf(initial) ? (value as T) : initial;
  } catch {
    return initial;
  }
}

/** Jak `useState`, ale wartość filtra `name` na tym ekranie zostaje po wyjściu i powrocie. `screen` zastępuje ścieżkę, gdy ta zmienia się w obrębie jednego ekranu. */
export function useFilterState<T>(name: string, initial: T, screen?: string): [T, Dispatch<SetStateAction<T>>] {
  const location = useLocation().pathname;
  const path = screen ?? location;
  const fallback = useRef(initial);
  fallback.current = initial;
  const json = useSyncExternalStore(
    (cb) => {
      listeners.add(cb);
      return () => listeners.delete(cb);
    },
    () => snapshot(`${user}|${path}`, name),
    () => null,
  );
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const value = useMemo(() => parse(json, fallback.current), [json, path, name]);
  const set = useCallback(
    (next: SetStateAction<T>) => {
      const page = `${user}|${path}`;
      const current = parse(snapshot(page, name), fallback.current);
      const resolved = typeof next === "function" ? (next as (prev: T) => T)(current) : next;
      const encoded = JSON.stringify(resolved);
      save(page, name, encoded === JSON.stringify(fallback.current) ? null : encoded);
    },
    [path, name],
  );
  return [value, set];
}
