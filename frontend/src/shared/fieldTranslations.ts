// SPDX-License-Identifier: LicenseRef-ABPM
import { useSyncExternalStore } from "react";
import { api } from "./api";
import { getLocale, useLocale } from "./i18n";

/** Wartości pól użytkownika w innych językach (np. nazwa agenta). `ref` wskazuje pole, np. `agent:<id>:name`. */

const cache = new Map<string, string | null>();
const waiting = new Map<string, Set<string>>();
const listeners = new Set<() => void>();
let version = 0;
let timer: ReturnType<typeof setTimeout> | null = null;

const keyOf = (locale: string, ref: string) => `${locale}|${ref}`;
const bump = () => {
  version += 1;
  for (const l of listeners) l();
};

async function flush() {
  timer = null;
  const jobs = [...waiting.entries()];
  waiting.clear();
  await Promise.all(
    jobs.map(async ([locale, refs]) => {
      const list = [...refs];
      try {
        const found = await api<Record<string, string>>("/translations/fields/resolve", { method: "POST", body: { refs: list, locale } });
        for (const ref of list) cache.set(keyOf(locale, ref), found[ref] ?? null);
      } catch {
        for (const ref of list) cache.set(keyOf(locale, ref), null);
      }
    }),
  );
  bump();
}

function want(locale: string, ref: string) {
  const k = keyOf(locale, ref);
  if (cache.has(k)) return;
  cache.set(k, null);
  const set = waiting.get(locale) ?? new Set<string>();
  set.add(ref);
  waiting.set(locale, set);
  if (!timer) timer = setTimeout(() => void flush(), 20);
}

/** Wartość pola w języku użytkownika; bez tłumaczenia zostaje oryginał (`fallback`). Pobiera paczkami. */
export function useLocalized(ref: string | null | undefined, fallback: string): string {
  const locale = useLocale();
  useSyncExternalStore(
    (cb) => {
      listeners.add(cb);
      return () => void listeners.delete(cb);
    },
    () => version,
  );
  if (!ref) return fallback;
  want(locale, ref);
  return cache.get(keyOf(locale, ref)) || fallback;
}

/** Jak `useLocalized`, ale dla wielu pól naraz: mapa odnośnik → przetłumaczona wartość (tylko pola z tłumaczeniem). */
export function useLocalizedMany(refs: string[]): Record<string, string> {
  const locale = useLocale();
  useSyncExternalStore(
    (cb) => {
      listeners.add(cb);
      return () => void listeners.delete(cb);
    },
    () => version,
  );
  const out: Record<string, string> = {};
  for (const ref of refs) {
    want(locale, ref);
    const v = cache.get(keyOf(locale, ref));
    if (v) out[ref] = v;
  }
  return out;
}

export const fieldValues = (ref: string) => api<Record<string, string>>(`/translations/fields?ref=${encodeURIComponent(ref)}`);

export async function saveFieldValue(ref: string, locale: string, value: string): Promise<void> {
  await api(`/translations/fields/${encodeURIComponent(locale)}?ref=${encodeURIComponent(ref)}`, { method: "PUT", body: { value } });
  cache.delete(keyOf(locale, ref));
  if (locale === getLocale()) want(locale, ref);
  bump();
}

export const translateField = (text: string, locale: string, format: "plain" | "markdown") =>
  api<{ text: string }>("/translations/fields/translate", { method: "POST", body: { text, locale, format } }).then((r) => r.text);

/** Do testów. */
export function resetFieldCache() {
  cache.clear();
  waiting.clear();
}
