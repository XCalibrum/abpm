// SPDX-License-Identifier: LicenseRef-ABPM
import { useSyncExternalStore } from "react";

/**
 * Styl graficzny ekranu logowania, Zatoki i sceny w czacie: `sea` (morze, statki, ośmiornica z rysunku) albo
 * `neuro` (profesjonalny: siatka neuronowa, ośmiornica i statki z połączonych węzłów). Preferencja przeglądarki.
 */
export type Look = "sea" | "neuro";

const KEY = "abpm.look";
const LEGACY_LOGIN_KEY = "abpm.login.style";
const EVENT = "abpm:look";

export const readLook = (): Look => {
  try {
    const v = localStorage.getItem(KEY);
    if (v === "neuro" || v === "sea") return v;
    return localStorage.getItem(LEGACY_LOGIN_KEY) === "classic" ? "neuro" : "sea";
  } catch {
    return "sea";
  }
};

export const saveLook = (look: Look) => {
  try {
    localStorage.setItem(KEY, look);
  } catch {
    /* preferencja tylko na tę sesję */
  }
  window.dispatchEvent(new Event(EVENT));
};

const subscribe = (cb: () => void) => {
  window.addEventListener(EVENT, cb);
  window.addEventListener("storage", cb);
  return () => {
    window.removeEventListener(EVENT, cb);
    window.removeEventListener("storage", cb);
  };
};

/** Aktualny styl; zmiana w Ustawieniach odświeża otwarte sceny bez przeładowania. */
export const useLook = (): Look => useSyncExternalStore(subscribe, readLook, () => "sea");
