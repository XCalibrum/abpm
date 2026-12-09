// SPDX-License-Identifier: LicenseRef-ABPM
/** Stan zapisów w tle: `api()` zgłasza tu każde żądanie zmieniające dane, a ośmiornica w rogu je pokazuje. */

import { useSyncExternalStore } from "react";

export type SaveState =
  | { phase: "idle"; pending: 0 }
  | { phase: "saving"; pending: number }
  | { phase: "saved"; pending: 0 }
  | { phase: "failed"; pending: 0; message: string };

let state: SaveState = { phase: "idle", pending: 0 };
let pending = 0;
let failure: string | null = null;
let timer: ReturnType<typeof setTimeout> | undefined;
const listeners = new Set<() => void>();

/** Po tylu ms znika „Zapisano” i błąd. */
export const SAVED_VISIBLE_MS = 2200;
export const FAILED_VISIBLE_MS = 7000;

function emit(next: SaveState) {
  state = next;
  listeners.forEach((l) => l());
}

/** Żądania, które nie są zapisem danych użytkownika (logowanie, wylogowanie). */
export function isTrackedSave(method: string, path: string): boolean {
  return method !== "GET" && method !== "HEAD" && !path.startsWith("/auth/");
}

export function saveStarted() {
  clearTimeout(timer);
  pending += 1;
  failure = null;
  emit({ phase: "saving", pending });
}

export function saveFinished(error?: string) {
  pending = Math.max(0, pending - 1);
  if (error) failure = error;
  if (pending > 0) return emit({ phase: "saving", pending });
  clearTimeout(timer);
  if (failure) {
    emit({ phase: "failed", pending: 0, message: failure });
    timer = setTimeout(() => emit({ phase: "idle", pending: 0 }), FAILED_VISIBLE_MS);
  } else {
    emit({ phase: "saved", pending: 0 });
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
