// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Co widzi człowiek: ekran zgłasza czatowi swój stan i to, co agent może na nim zrobić (`useAssistantView`).
 * Ekran bez zgłoszenia i tak ma czat: agent zna adres i tytuł.
 */
import { useEffect, useRef, useSyncExternalStore } from "react";

export interface ScreenSnapshot {
  kind: "generic" | "object_data" | "record";
  path: string;
  title: string;
  object_id?: string;
  record_id?: string;
  state?: Record<string, unknown>;
  selected?: string[];
}

export interface ApplyResult {
  ok: boolean;
  message?: string;
}

export interface AssistantView {
  kind: "object_data" | "record";
  objectId: string;
  recordId?: string;
  title: string;
  state: Record<string, unknown>;
  selected?: string[];
  /** wykonanie działania agenta na widoku (`set` na liście, `fill` w formularzu); nie zapisuje danych */
  apply: (op: string, args: Record<string, unknown>) => ApplyResult;
  /** po zapisie albo usunięciu przez agenta (`recordIds`: zmienione rekordy) */
  refresh: (recordIds: string[]) => void;
}

const views: { current: AssistantView }[] = [];

export function useAssistantView(view: AssistantView | null): void {
  const ref = useRef(view as AssistantView);
  if (view) ref.current = view;
  const active = !!view;
  useEffect(() => {
    if (!active) return;
    views.push(ref);
    return () => {
      views.splice(views.indexOf(ref), 1);
    };
  }, [active]);
}

export const currentView = (): AssistantView | null => views[views.length - 1]?.current ?? null;

/** Ekran do wysłania: zgłoszony widok, a bez niego adres i tytuł strony. */
export function snapshot(path: string): ScreenSnapshot {
  const view = currentView();
  if (!view) {
    const heading = document.querySelector("main h1")?.textContent ?? document.title;
    return { kind: "generic", path, title: heading.slice(0, 200) };
  }
  return {
    kind: view.kind,
    path,
    title: view.title.slice(0, 200),
    object_id: view.objectId,
    record_id: view.recordId ?? "",
    state: view.state,
    selected: (view.selected ?? []).slice(0, 200),
  };
}

// ekrany z własnym czatem (zadanie, edytor procesu): na jednym ekranie jest jedna ośmiornica
let own = 0;
const listeners = new Set<() => void>();
const subscribe = (l: () => void) => {
  listeners.add(l);
  return () => void listeners.delete(l);
};

export function useOwnAssistant(present = true): void {
  useEffect(() => {
    if (!present) return;
    own += 1;
    listeners.forEach((l) => l());
    return () => {
      own -= 1;
      listeners.forEach((l) => l());
    };
  }, [present]);
}

export const useHasOwnAssistant = (): boolean => useSyncExternalStore(subscribe, () => own > 0);
