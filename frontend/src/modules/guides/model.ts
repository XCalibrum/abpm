// SPDX-License-Identifier: LicenseRef-ABPM
import { useSyncExternalStore } from "react";
import { unframeSpotlight } from "@/shared/spotlight";

export type StepKind = "create" | "verify" | "talk" | "present";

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
  /** Prezentuj: w dymku jest ikona odsłuchu */
  listen?: boolean;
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

/** Ekrany aplikacji do wyboru w kroku „Prezentuj” (adres, klucz tekstu z menu). Pozycje menu z elementami mają też cel przez `menu`. */
export const SCREENS: { route: string; labelKey: string }[] = [
  { route: "/processes", labelKey: "nav.processes" },
  { route: "/agents", labelKey: "nav.agents" },
  { route: "/tasks", labelKey: "nav.tasks" },
  { route: "/forms", labelKey: "nav.forms" },
  { route: "/pages", labelKey: "nav.pages" },
  { route: "/guides", labelKey: "nav.guides" },
  { route: "/runs", labelKey: "nav.runs" },
  { route: "/log", labelKey: "nav.log" },
  { route: "/config/skills", labelKey: "nav.skills" },
  { route: "/config/knowledge", labelKey: "nav.knowledge" },
  { route: "/config/services", labelKey: "nav.services" },
  { route: "/config/credentials", labelKey: "nav.credentials" },
  { route: "/config/mcp", labelKey: "nav.mcp" },
  { route: "/config/triggers", labelKey: "nav.triggers" },
  { route: "/config/pages", labelKey: "nav.pages_config" },
  { route: "/config/objects", labelKey: "nav.objects" },
  { route: "/config/sharing", labelKey: "nav.sharing" },
  { route: "/settings", labelKey: "nav.settings" },
  { route: "/config/users", labelKey: "nav.users_groups" },
];

/** Ekran, do którego prowadzi krok. Rozmowa z agentem niesie gotowe pytanie w stanie nawigacji. */
export function stepTarget(step: GuideStep): { to: string; state?: { guidePrompt: string } | { showComments: true } } | null {
  if (step.kind === "present") return step.route ? { to: step.route } : null;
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

// --- „Prezentuj”: dymek od ośmiornicy w lewym dolnym rogu --------------------------------------------

export interface Presented {
  guideId: string;
  stepId: string;
  title: string;
  /** treść z edytora (HTML) */
  text: string;
  listen?: boolean;
}

let presented: Presented | null = null;
const presentListeners = new Set<() => void>();

/** Pokazuje dymek kroku „Prezentuj” (zostaje, aż użytkownik go zamknie). */
export function showPresented(next: Presented | null) {
  // zamknięty dymek zabiera też obramowanie elementu na liście
  if (!next) unframeSpotlight();
  presented = next;
  presentListeners.forEach((l) => l());
}

export function usePresented(): Presented | null {
  return useSyncExternalStore(
    (cb) => {
      presentListeners.add(cb);
      return () => presentListeners.delete(cb);
    },
    () => presented,
    () => null,
  );
}
