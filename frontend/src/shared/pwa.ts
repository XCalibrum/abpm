// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useState } from "react";

/** Zdarzenie Chromium/Edge/Android: przeglądarka pozwala wywołać własne okno instalacji. */
interface InstallPromptEvent extends Event {
  prompt(): Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed" }>;
}

let deferred: InstallPromptEvent | null = null;
const listeners = new Set<() => void>();
const notify = () => listeners.forEach((l) => l());

/** Rejestruje service worker (tylko w zbudowanej aplikacji, w trybie deweloperskim Vite nie ma powłoki do zapisania). */
export function registerServiceWorker(): void {
  if (typeof window === "undefined") return;
  window.addEventListener("beforeinstallprompt", (e) => {
    e.preventDefault();
    deferred = e as InstallPromptEvent;
    notify();
  });
  window.addEventListener("appinstalled", () => {
    deferred = null;
    notify();
  });
  if (!import.meta.env.PROD || !("serviceWorker" in navigator)) return;
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/sw.js").catch(() => undefined);
  });
}

export type InstallPlatform = "ios-safari" | "ios-other" | "android" | "desktop";

export function detectPlatform(ua: string, maxTouch: number, platform: string): InstallPlatform {
  const ios = /iPad|iPhone|iPod/.test(ua) || (platform === "MacIntel" && maxTouch > 1);
  if (ios) return /CriOS|FxiOS|EdgiOS|OPiOS|DuckDuckGo/.test(ua) ? "ios-other" : "ios-safari";
  return /Android/i.test(ua) ? "android" : "desktop";
}

export function isStandalone(): boolean {
  if (typeof window === "undefined") return false;
  const nav = navigator as Navigator & { standalone?: boolean };
  return window.matchMedia?.("(display-mode: standalone)").matches === true || nav.standalone === true;
}

export interface InstallState {
  platform: InstallPlatform;
  /** Aplikacja już działa jako zainstalowana. */
  installed: boolean;
  /** Przeglądarka sama pokaże okno instalacji po kliknięciu. */
  canPrompt: boolean;
  /** Wywołuje okno instalacji; zwraca, czy osoba się zgodziła. */
  install(): Promise<boolean>;
}

export function useInstall(): InstallState {
  const [, tick] = useState(0);
  useEffect(() => {
    const l = () => tick((n) => n + 1);
    listeners.add(l);
    return () => void listeners.delete(l);
  }, []);
  return {
    platform: detectPlatform(navigator.userAgent, navigator.maxTouchPoints, navigator.platform),
    installed: isStandalone(),
    canPrompt: deferred !== null,
    async install() {
      const e = deferred;
      if (!e) return false;
      await e.prompt();
      const { outcome } = await e.userChoice;
      deferred = null;
      notify();
      return outcome === "accepted";
    },
  };
}
