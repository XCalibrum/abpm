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
    // Małe ośmiornice (do ok. 60 px): kontury z `abpm-pencil` zlewają się w ziarnistą plamę, więc jasny grafit z jednym
    // gładkim obrysem, bez drżenia.
    '<filter id="abpm-pencil-small" x="-10%" y="-10%" width="120%" height="120%" color-interpolation-filters="sRGB">' +
    '<feColorMatrix type="saturate" values="0" result="gray"/>' +
    '<feComponentTransfer in="gray" result="light"><feFuncR type="linear" slope="0.9" intercept="0.18"/><feFuncG type="linear" slope="0.9" intercept="0.18"/><feFuncB type="linear" slope="0.9" intercept="0.19"/></feComponentTransfer>' +
    '<feMorphology in="SourceAlpha" operator="dilate" radius="1" result="grown"/>' +
    '<feFlood flood-color="#2a2a30"/><feComposite in2="grown" operator="in" result="outline"/>' +
    '<feMerge><feMergeNode in="outline"/><feMergeNode in="light"/></feMerge>' +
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
