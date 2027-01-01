// SPDX-License-Identifier: LicenseRef-ABPM
/** Stan zapisów w tle: `api()` zgłasza tu każde żądanie zmieniające dane, a ośmiornica w rogu je pokazuje. */

import { useSyncExternalStore } from "react";

export type SaveState =
  | { phase: "idle"; pending: 0 }
  | { phase: "saving"; pending: number }
  | { phase: "saved"; pending: 0; note?: string }
  | { phase: "failed"; pending: 0; message: string };

let state: SaveState = { phase: "idle", pending: 0 };
let pending = 0;
let failure: string | null = null;
// notowanie bieżącej partii żądań: klucze i18n operacji oraz liczba żądań bez notki
const notes = new Set<string>();
let plain = 0;
let timer: ReturnType<typeof setTimeout> | undefined;
const listeners = new Set<() => void>();

/** Po tylu ms znika „Zapisano” i błąd. */
export const SAVED_VISIBLE_MS = 2200;
export const FAILED_VISIBLE_MS = 7000;

function emit(next: SaveState) {
  state = next;
  listeners.forEach((l) => l());
}

/**
 * Żądania, które nie są zapisem danych użytkownika: logowanie, wylogowanie, linki do hasła i próby połączeń
 * (`/test`), podgląd wiadomości, edytor skryptu, a także pulsy obecności i przyjęcia zadania. Reszta `/auth/` (poczta, logowanie domenowe, zmiana hasła) to prawdziwe zapisy.
 */
const NOT_A_SAVE = /^(\/auth\/(login|logout|forgot|password-link\/|provider\/test|mail\/test|mail\/design\/(preview|test))|\/processes\/script\/|\/services\/connectors\/[^/]+\/check|\/services\/[^/]+\/query|\/objects\/external\/preview|\/database\/|\/presence\/|\/translations\/fields\/resolve|\/tasks\/[^/]+\/claim\/renew|\/view-assistant\/actions\/[^/]+\/(result|failed))/;

export function isTrackedSave(method: string, path: string): boolean {
  return method !== "GET" && method !== "HEAD" && !NOT_A_SAVE.test(path);
}

/**
 * Autozapis lokalny (preferencja w przeglądarce, układ widoku): nie ma żądania, więc ośmiornica dostaje
 * błysk „Zapisane” od razu. Kolejne wywołania w krótkim czasie łączą się w jeden pokaz.
 */
export function savedLocally(note?: string) {
  saveStarted(note);
  saveFinished();
}

interface Watch {
  count: number;
  error: string | null;
}
const watches = new Set<Watch>();
const WATCH_MS = 30_000;

/**
 * Obserwuje zapisy od tej chwili. Zwrócona funkcja czeka, aż się skończą, i mówi, ile ich było i z jakim błędem.
 * Czat na ekranie sprawdza tak, czy zatwierdzony zapis naprawdę przeszedł (`done` = nic już nie czeka).
 */
export function watchSaves(): () => Promise<Watch & { done: boolean }> {
  const watch: Watch = { count: 0, error: null };
  watches.add(watch);
  return async () => {
    for (let waited = 0; pending > 0 && waited < WATCH_MS; waited += 50) await new Promise((r) => setTimeout(r, 50));
    watches.delete(watch);
    return { ...watch, done: pending === 0 };
  };
}

export function saveStarted(note?: string) {
  clearTimeout(timer);
  watches.forEach((w) => (w.count += 1));
  pending += 1;
  failure = null;
  if (note) notes.add(note);
  else plain += 1;
  emit({ phase: "saving", pending });
}

export function saveFinished(error?: string) {
  pending = Math.max(0, pending - 1);
  if (error) {
    failure = error;
    watches.forEach((w) => (w.error = error));
  }
  if (pending > 0) return emit({ phase: "saving", pending });
  clearTimeout(timer);
  // cała partia to jedna notowana operacja → ośmiornica powie konkretnie, co się stało; inaczej ogólnie
  const note = plain === 0 && notes.size === 1 ? notes.values().next().value : undefined;
  notes.clear();
  plain = 0;
  if (failure) {
    emit({ phase: "failed", pending: 0, message: failure });
    timer = setTimeout(() => emit({ phase: "idle", pending: 0 }), FAILED_VISIBLE_MS);
  } else {
    emit({ phase: "saved", pending: 0, note });
    timer = setTimeout(() => emit({ phase: "idle", pending: 0 }), SAVED_VISIBLE_MS);
  }
  failure = null;
}

export function dismissSaveStatus() {
  if (pending === 0) {
    clearTimeout(timer);
    emit({ phase: "idle", pending: 0 });
  }
}

export function useSaveStatus(): SaveState {
  return useSyncExternalStore(
    (cb) => {
      listeners.add(cb);
      return () => listeners.delete(cb);
    },
    () => state,
  );
}
