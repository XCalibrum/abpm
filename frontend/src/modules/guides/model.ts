// SPDX-License-Identifier: LicenseRef-ABPM
import { useSyncExternalStore } from "react";

export type StepKind = "create" | "verify" | "talk";

export interface GuideStep {
  id: string;
  kind: StepKind;
  title: string;
  text: string;
  /** pozycja menu (Utwórz, Zweryfikuj) */
  menu?: string;
  menu_label_key?: string;
  item_id?: string | null;
  item_name?: string;
  /** chodzi o rekord obiektu (menu Obiekty) */
  on_record?: boolean;
  record_id?: string | null;
  record_name?: string;
  agent_id?: string | null;
  agent_name?: string;
  /** gotowe pytanie do agenta; fragmenty w [nawiasach] użytkownik uzupełnia */
  prompt?: string;
  /** element albo agent już nie istnieje */
  missing?: boolean;
  /** Zweryfikuj: po przejściu do kroku otwiera się kolumna komentarzy elementu */
  show_comments?: boolean;
  /** ekran w aplikacji, do którego prowadzi krok (lista menu albo element) */
  route?: string;
}

export interface GuideSummary {
  id: string;
  name: string;
  description: string;
  visibility: "private" | "public";
  /** wspólny stan: wszyscy z dostępem widzą ten sam postęp, inaczej każdy ma własny */
  shared_progress: boolean;
  folder_id: string | null;
  can_edit: boolean;
  step_count: number;
  done_count: number;
  status: "todo" | "active" | "done";
  updated_at: string;
}

export interface Guide extends Omit<GuideSummary, "step_count" | "done_count" | "status"> {
  steps: GuideStep[];
}

export interface Progress {
  guide_id: string;
  status: "todo" | "active" | "done";
  started_at: string | null;
  done: string[];
  total: number;
}

export interface MenuOption {
  key: string;
  label_key: string;
  route: string;
}

export interface Browse {
  folders: { id: string; name: string }[];
  path: { id: string; name: string }[];
  items: { id: string; name: string }[];
  total: number;
}

/** Tekst pytania podzielony na zwykłe części i fragmenty `[do uzupełnienia]` (te dostają kolor). */
export function promptParts(text: string): { text: string; slot: boolean }[] {
  return text
    .split(/(\[[^\]]+\])/)
    .filter(Boolean)
    .map((part) => ({ text: part, slot: /^\[[^\]]+\]$/.test(part) }));
}

/** Ekran, do którego prowadzi krok. Rozmowa z agentem niesie gotowe pytanie w stanie nawigacji. */
export function stepTarget(step: GuideStep): { to: string; state?: { guidePrompt: string } | { showComments: true } } | null {
  if (step.missing) return null;
  if (step.kind === "talk") return step.agent_id ? { to: `/agents/${step.agent_id}/chat`, state: { guidePrompt: step.prompt ?? "" } } : null;
  if (!step.route) return null;
  return step.show_comments && step.kind === "verify" ? { to: step.route, state: { showComments: true } } : { to: step.route };
}

// --- aktywny przewodnik: ten, który widać w trzeciej kolumnie -----------------------------------

const KEY = "abpm.guide.active";
const listeners = new Set<() => void>();

export const activeGuideId = (): string | null => {
  try {
    return localStorage.getItem(KEY);
  } catch {
    return null;
  }
};

export function setActiveGuide(id: string | null) {
  try {
    if (id) localStorage.setItem(KEY, id);
    else localStorage.removeItem(KEY);
  } catch {
    /* bez zapisu kolumna działa do odświeżenia karty */
  }
  listeners.forEach((l) => l());
}

export function useActiveGuide(): string | null {
  return useSyncExternalStore(
    (cb) => {
      listeners.add(cb);
      window.addEventListener("storage", cb);
      return () => {
        listeners.delete(cb);
        window.removeEventListener("storage", cb);
      };
    },
    activeGuideId,
    () => null,
  );
}
