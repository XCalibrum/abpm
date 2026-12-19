// SPDX-License-Identifier: LicenseRef-ABPM
import { useSyncExternalStore } from "react";

/**
 * Motyw sezonowy: delikatna warstwa na ekranie i dodatki na ośmiornicy (czapka, kurczaczek).
 * To ustawienie systemowe `ui.season` (Ustawienia, System, Wygląd). Serwer podaje je też przed zalogowaniem
 * (`GET /settings/public`), ostatnią znaną wartość pamiętamy w przeglądarce.
 */
export const SEASONS = ["none", "easter", "christmas", "spring", "summer", "autumn", "winter"] as const;
export type Season = (typeof SEASONS)[number];

export const SEASON_KEY = "ui.season";
const CACHE = "abpm.season.cache";

export const isSeason = (v: unknown): v is Season => SEASONS.includes(v as Season);

let current: Season = (() => {
  try {
    const v = localStorage.getItem(CACHE);
    return isSeason(v) ? v : "none";
  } catch {
    return "none";
  }
})();
const listeners = new Set<() => void>();

export const readSeason = (): Season => current;

export function setSeason(season: Season): void {
  if (season === current) return;
  current = season;
  try {
    localStorage.setItem(CACHE, season);
  } catch {
    /* tylko na tę sesję */
  }
  listeners.forEach((cb) => cb());
}

const subscribe = (cb: () => void) => {
  listeners.add(cb);
  return () => {
    listeners.delete(cb);
  };
};

export function useSeason(): Season {
  return useSyncExternalStore(subscribe, readSeason, () => "none");
}
