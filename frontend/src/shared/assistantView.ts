// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Co widzi człowiek: ekran zgłasza czatowi swój stan i to, co agent może na nim zrobić (`useAssistantView`, dla list
 * `useAssistantList`). Ekran bez zgłoszenia i tak ma czat: agent zna adres i tytuł. Rejestr leży w `shared`, bo
 * zgłaszają się do niego także wspólne kontrolki (`design_system`), a czat (`view_assistant`) z nich korzysta.
 */
import { useEffect, useRef, useSyncExternalStore } from "react";

export interface ScreenSnapshot {
  kind: "generic" | "object_data" | "record" | "list" | "form";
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
  /** co agent wpisał w formularzu, z cofnięciem w tej karcie */
  filled?: { labels: string[]; saves: boolean; undo: () => void | Promise<void> };
}

export interface AssistantView {
  kind: "object_data" | "record" | "list" | "form";
  objectId?: string;
  recordId?: string;
  /** brak = nagłówek ekranu */
  title?: string;
  state: Record<string, unknown>;
  selected?: string[];
  /** wykonanie działania agenta na widoku (`set` na liście, `fill` w formularzu); nie zapisuje danych */
  apply: (op: string, args: Record<string, unknown>) => ApplyResult | Promise<ApplyResult>;
  /** po zapisie albo usunięciu przez agenta (`recordIds`: zmienione rekordy) */
  refresh?: (recordIds: string[]) => void;
  /** treść ekranu czytana w chwili wysyłania (ustawienia, strona dla oglądającego) */
  outline?: () => string;
  /** człowiek zapisał formularz: wyróżnienia znikają */
  saved?: () => void;
  /** lista skończyła się wczytywać po zmianie widoku */
  ready?: boolean;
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
  const heading = (view?.title || (document.querySelector("main h1")?.textContent ?? document.title)).slice(0, 200);
  if (!view) return { kind: "generic", path, title: heading };
  return {
    kind: view.kind,
    path,
    title: heading,
    object_id: view.objectId ?? "",
    record_id: view.recordId ?? "",
    state: view.outline ? { ...view.state, outline: view.outline() } : view.state,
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
