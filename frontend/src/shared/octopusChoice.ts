// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Czy człowiek chce widzieć ośmiornicę z czatem w rogu (Moje ustawienia). Wybór należy do tej przeglądarki, jak motyw.
 * Skrót działa zawsze, także przy ukrytej, i tylko w oknie XBPM.
 */
import { useSyncExternalStore } from "react";

const KEY = "abpm.octopus.hidden";
export const OCTOPUS_SHORTCUT = "Ctrl+.";

function read(): boolean {
  try {
    return localStorage.getItem(KEY) === "1";
  } catch {
    return false;
  }
}

const listeners = new Set<() => void>();
const subscribe = (l: () => void) => {
  listeners.add(l);
  return () => void listeners.delete(l);
};
let hidden: boolean | null = null;
const current = () => hidden ?? read();

export function setOctopusHidden(next: boolean): void {
  hidden = null;
  try {
    if (next) localStorage.setItem(KEY, "1");
    else localStorage.removeItem(KEY);
  } catch {
    hidden = next; // pamięć przeglądarki niedostępna: wybór na tę sesję
  }
  listeners.forEach((l) => l());
}

export const useOctopusHidden = (): boolean => useSyncExternalStore(subscribe, current, () => false);
