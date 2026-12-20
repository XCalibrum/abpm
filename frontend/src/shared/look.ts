// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useSyncExternalStore } from "react";
import { syncTranslations } from "./translations";
import { api } from "./api";
import { isSeason, setSeason } from "./season";
import { setThemeDefault } from "./theme";

/**
 * Styl graficzny ekranu logowania, Zatoki i sceny w czacie: `sea` (morze, statki, ośmiornica z rysunku) albo
 * `neuro` (profesjonalny: siatka neuronowa, ośmiornica i statki z połączonych węzłów).
 * To ustawienie systemowe (`ui.look`, Ustawienia, System), wspólne dla wszystkich. Serwer podaje je też przed
 * zalogowaniem (`GET /settings/public`), a ostatnią znaną wartość pamiętamy w przeglądarce, żeby ekran nie mrugał.
 */
export type Look = "sea" | "neuro";

export const LOOK_KEY = "ui.look";
const CACHE = "abpm.look.cache";

const valid = (v: unknown): v is Look => v === "sea" || v === "neuro";

function cached(): Look {
  try {
    const v = localStorage.getItem(CACHE);
    return valid(v) ? v : "sea";
  } catch {
    return "sea";
  }
}

let current: Look = cached();
const listeners = new Set<() => void>();

export const readLook = (): Look => current;

/** Przyjmuje wartość z serwera (albo świeżo zapisaną w Ustawieniach) i odświeża otwarte sceny. */
export function setLook(look: Look): void {
  if (look === current) return;
  current = look;
  try {
    localStorage.setItem(CACHE, look);
  } catch {
    /* tylko na tę sesję */
  }
  listeners.forEach((cb) => cb());
}

let loading: Promise<void> | null = null;

/** Pobiera styl z serwera (raz na wczytanie strony; błąd zostawia ostatnią znaną wartość). */
export function syncLook(force = false): Promise<void> {
  if (loading && !force) return loading;
  void syncTranslations();
  loading = api<{ look?: string; logo?: string; season?: string; theme?: string }>("/settings/public").then(
    (r) => {
      if (valid(r.look)) setLook(r.look);
      if (isSeason(r.season)) setSeason(r.season);
      setThemeDefault(r.theme);
      setLogo(typeof r.logo === "string" ? r.logo : "");
    },
    () => undefined,
  );
  return loading;
}

const subscribe = (cb: () => void) => {
  listeners.add(cb);
  return () => {
    listeners.delete(cb);
  };
};

export function useLook(): Look {
  useEffect(() => {
    void syncLook();
  }, []);
  return useSyncExternalStore(subscribe, readLook, () => "sea");
}

/** Logo firmy (id obrazu, pusty = brak): ustawienie systemowe `ui.logo`, ostatnią wartość pamiętamy jak styl. */
const LOGO_CACHE = "abpm.logo.cache";
let logo = (() => {
  try {
    return localStorage.getItem(LOGO_CACHE) ?? "";
  } catch {
    return "";
  }
})();

export function setLogo(id: string): void {
  if (id === logo) return;
  logo = id;
  try {
    localStorage.setItem(LOGO_CACHE, id);
  } catch {
    /* tylko na tę sesję */
  }
  listeners.forEach((cb) => cb());
}

export function useLogo(): string {
  useEffect(() => {
    void syncLook();
  }, []);
  return useSyncExternalStore(subscribe, () => logo, () => "");
}
