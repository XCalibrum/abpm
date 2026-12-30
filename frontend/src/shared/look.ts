// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useSyncExternalStore } from "react";
import { syncTranslations } from "./translations";
import { api } from "./api";
import { isSeason, setSeason } from "./season";
import { setThemeDefault } from "./theme";

/**
 * Styl graficzny ekranu logowania, Zatoki i sceny w czacie: `sea` (morze, statki, ośmiornica z rysunku) albo
 * `neuro` (profesjonalny: siatka neuronowa, ośmiornica i statki z połączonych węzłów) albo `drones`
 * (techniczny: agent to wieża obronna, zadanie to dron, który wieża zestrzeliwuje) albo `penguins` (Antarktyda:
 * agent to pingwin, zadanie to ryba, w scenach same zwierzęta, bez ludzi i bez małp).
 * To ustawienie systemowe (`ui.look`, Ustawienia, System), wspólne dla wszystkich. Serwer podaje je też przed
 * zalogowaniem (`GET /settings/public`), a ostatnią znaną wartość pamiętamy w przeglądarce, żeby ekran nie mrugał.
 */
export type Look = "sea" | "neuro" | "drones" | "penguins";

export const LOOK_KEY = "ui.look";
const CACHE = "abpm.look.cache";

const valid = (v: unknown): v is Look => v === "sea" || v === "neuro" || v === "drones" || v === "penguins";

function cached(): Look {
  try {
    const v = localStorage.getItem(CACHE);
    return valid(v) ? v : "sea";
  } catch {
    return "sea";
  }
}

let current: Look = cached();

/**
 * Styl „ołówek” dla looku `sea`: wspólny filtr SVG (drżąca kreska i przygaszone kolory), do którego odwołuje się
 * `index.css` przy ośmiornicach i płótnach. Atrybut `data-look` na `<html>` włącza go wszędzie naraz.
 */
function applyLook(look: Look): void {
  if (typeof document === "undefined") return;
  document.documentElement.dataset.look = look;
  if (document.getElementById("abpm-filters")) return;
  const host = document.createElement("div");
  host.setAttribute("aria-hidden", "true");
  host.style.cssText = "position:absolute;width:0;height:0;overflow:hidden;pointer-events:none";
  // Rysik jak czarny ołówek: tylko kontury (krawędzie koloru i sylwetki), bez wypełnień. Siła krawędzi daje odcień
  // grafitu. `abpm-pencil` dodatkowo drży (ręka), `abpm-lines` jest samym konturem (duże, animowane płótna).
  const edges = (slope: number, cut: number, blur: number) =>
    '<feFlood flood-color="#8a8a8a" result="bg"/>' +
    '<feComposite in="SRC" in2="bg" operator="over" result="flat"/>' +
    '<feConvolveMatrix in="flat" order="3" kernelMatrix="-1 -1 -1 -1 8 -1 -1 -1 -1" preserveAlpha="true" edgeMode="duplicate" result="e1"/>' +
    '<feConvolveMatrix in="flat" order="3" kernelMatrix="1 1 1 1 -8 1 1 1 1" preserveAlpha="true" edgeMode="duplicate" result="e2"/>' +
    '<feComposite in="e1" in2="e2" operator="arithmetic" k1="0" k2="1" k3="1" k4="0"/>' +
    '<feColorMatrix type="matrix" values="0 0 0 0 0.16  0 0 0 0 0.16  0 0 0 0 0.19  2.4 2.4 2.4 0 0"/>' +
    `<feComponentTransfer><feFuncA type="linear" slope="${slope}" intercept="${-cut}"/></feComponentTransfer>` +
    // lekkie rozmycie i ponowne wzmocnienie sklejają przerywane odcinki w ciągłą linię (bez migotania przy ruchu)
    `<feGaussianBlur stdDeviation="${blur}"/><feComponentTransfer><feFuncA type="linear" slope="1.7" intercept="-0.05"/></feComponentTransfer>`;
  host.innerHTML =
    '<svg width="0" height="0"><defs>' +
    '<filter id="abpm-pencil" x="-5%" y="-5%" width="110%" height="110%" color-interpolation-filters="sRGB">' +
    '<feTurbulence type="fractalNoise" baseFrequency="0.035" numOctaves="2" seed="7" result="wob"/>' +
    '<feDisplacementMap in="SourceGraphic" in2="wob" scale="3.2" xChannelSelector="R" yChannelSelector="G" result="SRC"/>' +
    edges(1.1, 0.55, 0.5) +
    '</filter>' +
    // Małe ośmiornice (do ok. 60 px): ten sam ołówek, ale z mniejszym drżeniem i rozmyciem. Drobiazgi (przyssawki,
    // plamki) chowa `index.css`, bo zlewały się w ziarnistą plamę.
    '<filter id="abpm-pencil-small" x="-5%" y="-5%" width="110%" height="110%" color-interpolation-filters="sRGB">' +
    '<feTurbulence type="fractalNoise" baseFrequency="0.035" numOctaves="2" seed="7" result="wob"/>' +
    '<feDisplacementMap in="SourceGraphic" in2="wob" scale="1" xChannelSelector="R" yChannelSelector="G" result="SRC"/>' +
    edges(1.1, 0.55, 0.35) +
    '</filter>' +
    '<filter id="abpm-lines" x="0" y="0" width="100%" height="100%" color-interpolation-filters="sRGB">' +
    edges(3, 0.6, 1).replace('in="SRC" in2="bg" operator="over" result="flat"/>', 'in="SourceGraphic" in2="bg" operator="over" result="flat0"/><feGaussianBlur in="flat0" stdDeviation="1.3" result="flat"/>') +
    '</filter></defs></svg>';
  host.id = "abpm-filters";
  document.body.appendChild(host);
}
if (typeof document !== "undefined") {
  if (document.body) applyLook(current);
  else document.addEventListener("DOMContentLoaded", () => applyLook(current), { once: true });
}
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

let loading: Promise<void> | null = null;

/** Styl schematu procesu: ustawienie systemowe `ui.canvas_style` (Ustawienia, Procesy), wspólne dla wszystkich. */
export type CanvasStyle = "standard" | "neutral" | "neurolink";
export const CANVAS_KEY = "ui.canvas_style";
export const CANVAS_STYLES: readonly CanvasStyle[] = ["standard", "neutral", "neurolink"];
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
  loading = api<{ look?: string; canvas?: string; direction?: string; logo?: string; season?: string; theme?: string }>("/settings/public").then(
    (r) => {
      if (valid(r.look)) setLook(r.look);
      if (isCanvasStyle(r.canvas)) setCanvasStyle(r.canvas);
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
