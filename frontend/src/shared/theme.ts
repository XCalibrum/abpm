// SPDX-License-Identifier: LicenseRef-ABPM
import { useSyncExternalStore } from "react";

/** Wybór użytkownika; „system” podąża za ustawieniem systemu operacyjnego, „default” = domyślny motyw organizacji. */
export type ThemeChoice = "default" | "light" | "dark" | "system";
/** Motyw obowiązujący (własny albo domyślny organizacji). */
export type ThemePreference = "light" | "dark" | "system";
export type ResolvedTheme = "light" | "dark";

export const THEME_KEY = "ui.theme";
const KEY = "abpm.theme";
const DEFAULT_KEY = "abpm.theme.default";
const listeners = new Set<() => void>();

const valid = (v: unknown): v is ThemePreference => v === "light" || v === "dark" || v === "system";

function read(key: string): ThemePreference | null {
  try {
    const v = localStorage.getItem(key);
    return valid(v) ? v : null;
  } catch {
    return null; // pamięć przeglądarki niedostępna
  }
}

function systemPrefersDark(): boolean {
  return typeof window !== "undefined" && typeof window.matchMedia === "function" && window.matchMedia("(prefers-color-scheme: dark)").matches;
}

export function resolveTheme(pref: ThemePreference): ResolvedTheme {
  if (pref === "system") return systemPrefersDark() ? "dark" : "light";
  return pref;
}

/** Własny wybór użytkownika (null = nie nadpisał) i domyślny motyw organizacji (ostatni znany z serwera). */
let override: ThemePreference | null = read(KEY);
let orgDefault: ThemePreference = read(DEFAULT_KEY) ?? "light";
const effective = (): ThemePreference => override ?? orgDefault;

function notify() {
  apply();
  listeners.forEach((l) => l());
}

function apply() {
  const resolved = resolveTheme(effective());
  const root = document.documentElement;
  root.classList.toggle("dark", resolved === "dark");
  root.style.colorScheme = resolved;
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content", resolved === "dark" ? "#0d0f15" : "#ffffff");
}

export function setThemePreference(next: ThemeChoice): void {
  override = next === "default" ? null : next;
  try {
    if (override) localStorage.setItem(KEY, override);
    else localStorage.removeItem(KEY);
  } catch {
    /* ignorujemy, wybór obowiązuje do końca sesji */
  }
  notify();
}

/** Domyślny motyw organizacji z serwera (`ui.theme`); obowiązuje, dopóki użytkownik nie wybrał własnego. */
export function setThemeDefault(next: unknown): void {
  if (!valid(next) || next === orgDefault) return;
  orgDefault = next;
  try {
    localStorage.setItem(DEFAULT_KEY, next);
  } catch {
    /* tylko na tę sesję */
  }
  notify();
}

let watching = false;

/** Wywołaj raz przed renderowaniem; dla „system” nasłuchuje zmian ustawienia OS (bez duplikatów przy ponownym wywołaniu). */
export function initTheme(): void {
  override = read(KEY);
  orgDefault = read(DEFAULT_KEY) ?? "light";
  apply();
  if (watching || typeof window.matchMedia !== "function") return;
  const mql = window.matchMedia("(prefers-color-scheme: dark)");
  const onChange = () => {
    if (effective() !== "system") return;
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

export function useTheme(): { choice: ThemeChoice; resolved: ResolvedTheme; setChoice: (c: ThemeChoice) => void } {
  const choice = useSyncExternalStore(subscribe, () => override ?? "default", () => "default" as ThemeChoice);
  const resolved = useSyncExternalStore(subscribe, () => resolveTheme(effective()), () => "light" as ResolvedTheme);
  return { choice, resolved, setChoice: setThemePreference };
}
