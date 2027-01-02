// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useSyncExternalStore } from "react";
import { syncTranslations } from "./translations";
import { api } from "./api";
import { toPageLook, type PageLook } from "./pageLooks";
import { isSeason, setSeason } from "./season";
import { setThemeDefault } from "./theme";

/**
 * Styl graficzny ekranu logowania, Zatoki i sceny w czacie: `sea` (morze, statki, ośmiornica z rysunku) albo
 * `neuro` (profesjonalny: siatka neuronowa, ośmiornica i statki z połączonych węzłów) albo `drones`
 * (techniczny: agent to wieża obronna, zadanie to dron, który wieża zestrzeliwuje) albo `penguins` (Antarktyda:
 * agent to pingwin, zadanie to ryba, w scenach same zwierzęta, bez ludzi i bez małp) albo `egypt` (Egipt:
 * agent to wielbłąd, zadanie to skarabeusz, w tle piramidy, Sfinks, wielbłądy i afrykańskie ptaki) albo `volcano`
 * (dinozaur i lecące meteoryty) albo `space` (rakieta, asteroidy i UFO) albo `dungeon` (krasnolud i ogniste potwory)
 * albo `elves` (elf z łukiem i leśne jedzenie) albo `cats` (salon, koty i myszy) albo `dogs` (podwórko, psy i kości)
 * albo `christmas` (Święta: Mikołaj i pomocnicy, prezenty, sanie z reniferami, choinka).
 * To ustawienie systemowe (`ui.look`, Ustawienia, System), wspólne dla wszystkich. Serwer podaje je też przed
 * zalogowaniem (`GET /settings/public`), a ostatnią znaną wartość pamiętamy w przeglądarce, żeby ekran nie mrugał.
 */
export const CRITTER_LOOKS = ["penguins", "egypt", "volcano", "space", "dungeon", "elves", "cats", "dogs", "christmas"] as const;
export type CritterLook = (typeof CRITTER_LOOKS)[number];
export const LOOKS = ["sea", "neuro", "drones", ...CRITTER_LOOKS] as const;
export type Look = (typeof LOOKS)[number];

/** Style z postacią, która sama atakuje zadania (pingwin ryby, dinozaur meteoryty; rysunki w `shared/worlds`). */
export const isCritterLook = (look: string | undefined): look is CritterLook => CRITTER_LOOKS.includes(look as CritterLook);

export const LOOK_KEY = "ui.look";
const CACHE = "abpm.look.cache";

export const isLook = (v: unknown): v is Look => LOOKS.includes(v as Look);

function cached(): Look {
  try {
    const v = localStorage.getItem(CACHE);
    return isLook(v) ? v : "sea";
  } catch {
    return "sea";
  }
}

let current: Look = cached();

/** Atrybut `data-look` na `<html>`: po nim `index.css` dopasowuje szczegóły do stylu. */
function applyLook(look: Look): void {
  if (typeof document !== "undefined") document.documentElement.dataset.look = look;
}
applyLook(current);
const listeners = new Set<() => void>();

export const readLook = (): Look => current;

/** Przyjmuje wartość z serwera (albo świeżo zapisaną w Ustawieniach) i odświeża otwarte sceny. */
export function setLook(look: Look): void {
  if (look === current) return;
  current = look;
  applyLook(look);
  try {
    localStorage.setItem(CACHE, look);
  } catch {
    /* tylko na tę sesję */
  }
  listeners.forEach((cb) => cb());
}

/** Fotorealistyczne grafiki zamiast rysunków (`ui.look_photo`). Pliki w `public/photo/<styl>/`. */
export const PHOTO_KEY = "ui.look_photo";
export const PHOTO_LOOKS: readonly Look[] = ["penguins"];
const PHOTO_CACHE = "abpm.photo.cache";
let photo = (() => {
  try {
    return localStorage.getItem(PHOTO_CACHE) === "1";
  } catch {
    return false;
  }
})();

export const readPhoto = (): boolean => photo && PHOTO_LOOKS.includes(current);
export const photoUrl = (name: string): string => `/photo/penguins/${name}.webp`;

const images = new Map<string, HTMLImageElement>();
/** Obraz do rysowania na canvasie; `null`, dopóki się wczytuje. */
export function photoImage(name: string): HTMLImageElement | null {
  let image = images.get(name);
  if (!image) {
    image = new Image();
    image.src = photoUrl(name);
    images.set(name, image);
  }
  return image.complete && image.naturalWidth > 0 ? image : null;
}

export function setPhoto(next: boolean): void {
  if (next === photo) return;
  photo = next;
  try {
    localStorage.setItem(PHOTO_CACHE, next ? "1" : "0");
  } catch {
    /* tylko na tę sesję */
  }
  listeners.forEach((cb) => cb());
}

export function usePhoto(): boolean {
  useEffect(() => {
    void syncLook();
  }, []);
  return useSyncExternalStore(subscribe, readPhoto, () => false);
}

let loading: Promise<void> | null = null;

/** Styl schematu procesu: ustawienie systemowe `ui.canvas_style` (Ustawienia, Procesy), wspólne dla wszystkich. */
export type CanvasStyle = "standard" | "neutral" | "neurolink" | "volcano" | "water" | "earth";
export const CANVAS_KEY = "ui.canvas_style";
export const CANVAS_STYLES: readonly CanvasStyle[] = ["standard", "neutral", "neurolink", "volcano", "water", "earth"];
const CANVAS_CACHE = "abpm.canvas.cache";

export const isCanvasStyle = (v: unknown): v is CanvasStyle => CANVAS_STYLES.includes(v as CanvasStyle);

let canvas: CanvasStyle = (() => {
  try {
    const v = localStorage.getItem(CANVAS_CACHE);
    return isCanvasStyle(v) ? v : "standard";
  } catch {
    return "standard";
  }
})();

export function setCanvasStyle(next: CanvasStyle): void {
  if (next === canvas) return;
  canvas = next;
  try {
    localStorage.setItem(CANVAS_CACHE, next);
  } catch {
    /* tylko na tę sesję */
  }
  listeners.forEach((cb) => cb());
}

export function useCanvasStyle(): CanvasStyle {
  useEffect(() => {
    void syncLook();
  }, []);
  return useSyncExternalStore(subscribe, () => canvas, () => "standard");
}

/** Systemowy styl graficzny stron (`ui.page_style`) dla wykresów poza stronami, np. w „Wykorzystaniu AI”. */
let pageLook: PageLook = "plain";

export function setSystemPageLook(next: PageLook): void {
  if (next === pageLook) return;
  pageLook = next;
  listeners.forEach((cb) => cb());
}

export function useSystemPageLook(): PageLook {
  useEffect(() => {
    void syncLook();
  }, []);
  return useSyncExternalStore(subscribe, () => pageLook, () => "plain");
}

/** Kierunek schematu procesu: ustawienie systemowe `ui.canvas_direction` (Ustawienia, Procesy). */
export type CanvasDirection = "vertical" | "horizontal";
export const DIRECTION_KEY = "ui.canvas_direction";
export const CANVAS_DIRECTIONS: readonly CanvasDirection[] = ["vertical", "horizontal"];
const DIRECTION_CACHE = "abpm.canvas.direction.cache";

export const isCanvasDirection = (v: unknown): v is CanvasDirection => CANVAS_DIRECTIONS.includes(v as CanvasDirection);

let direction: CanvasDirection = (() => {
  try {
    const v = localStorage.getItem(DIRECTION_CACHE);
    return isCanvasDirection(v) ? v : "vertical";
  } catch {
    return "vertical";
  }
})();

export function setCanvasDirection(next: CanvasDirection): void {
  if (next === direction) return;
  direction = next;
  try {
    localStorage.setItem(DIRECTION_CACHE, next);
  } catch {
    /* tylko na tę sesję */
  }
  listeners.forEach((cb) => cb());
}

export function useCanvasDirection(): CanvasDirection {
  useEffect(() => {
    void syncLook();
  }, []);
  return useSyncExternalStore(subscribe, () => direction, () => "vertical");
}

/** Pobiera styl z serwera (raz na wczytanie strony; błąd zostawia ostatnią znaną wartość). */
export function syncLook(force = false): Promise<void> {
  if (loading && !force) return loading;
  void syncTranslations();
  loading = api<{ photo?: boolean; look?: string; canvas?: string; page_style?: string; direction?: string; logo?: string; season?: string; theme?: string }>("/settings/public").then(
    (r) => {
      if (isLook(r.look)) setLook(r.look);
      if (typeof r.photo === "boolean") setPhoto(r.photo);
      if (isCanvasStyle(r.canvas)) setCanvasStyle(r.canvas);
      setSystemPageLook(toPageLook(r.page_style));
      if (isCanvasDirection(r.direction)) setCanvasDirection(r.direction);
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
