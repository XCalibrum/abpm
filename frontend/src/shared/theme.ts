// SPDX-License-Identifier: LicenseRef-ABPM
import { useSyncExternalStore } from "react";

/** Preferencja użytkownika; „system” podąża za ustawieniem systemu operacyjnego. */
export type ThemePreference = "light" | "dark" | "system";
export type ResolvedTheme = "light" | "dark";

const KEY = "abpm.theme";
const listeners = new Set<() => void>();

function readPreference(): ThemePreference {
  try {
    const v = localStorage.getItem(KEY);
    if (v === "light" || v === "dark" || v === "system") return v;
  } catch {
    /* pamięć przeglądarki niedostępna — domyślnie jasny */
  }
  return "light";
}

function systemPrefersDark(): boolean {
  return typeof window !== "undefined" && typeof window.matchMedia === "function" && window.matchMedia("(prefers-color-scheme: dark)").matches;
}

export function resolveTheme(pref: ThemePreference): ResolvedTheme {
  if (pref === "system") return systemPrefersDark() ? "dark" : "light";
  return pref;
}

let preference: ThemePreference = readPreference();

function apply() {
  const resolved = resolveTheme(preference);
  const root = document.documentElement;
  root.classList.toggle("dark", resolved === "dark");
  root.style.colorScheme = resolved;
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content", resolved === "dark" ? "#0d0f15" : "#ffffff");
}

export function setThemePreference(next: ThemePreference): void {
  preference = next;
  try {
    localStorage.setItem(KEY, next);
  } catch {
    /* ignorujemy — preferencja obowiązuje do końca sesji */
  }
  apply();
  listeners.forEach((l) => l());
}

let watching = false;

/** Wywołaj raz przed renderowaniem; dla „system” nasłuchuje zmian ustawienia OS (bez duplikatów przy ponownym wywołaniu). */
export function initTheme(): void {
  preference = readPreference();
  apply();
  if (watching || typeof window.matchMedia !== "function") return;
  const mql = window.matchMedia("(prefers-color-scheme: dark)");
  const onChange = () => {
    if (preference !== "system") return;
    apply();
    listeners.forEach((l) => l());
  };
  // Safari < 14 zna tylko addListener — brak nasłuchu nie może przerwać startu aplikacji.
  if (typeof mql.addEventListener === "function") mql.addEventListener("change", onChange);
  else if (typeof mql.addListener === "function") mql.addListener(onChange);
  watching = true;
}

function subscribe(cb: () => void) {
  listeners.add(cb);
  return () => {
    listeners.delete(cb);
  };
}

export function useTheme(): { preference: ThemePreference; resolved: ResolvedTheme; setPreference: (p: ThemePreference) => void } {
  const pref = useSyncExternalStore(subscribe, () => preference, () => "light" as ThemePreference);
  const resolved = useSyncExternalStore(subscribe, () => resolveTheme(preference), () => "light" as ResolvedTheme);
  return { preference: pref, resolved, setPreference: setThemePreference };
}
