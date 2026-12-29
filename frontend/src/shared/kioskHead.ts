// SPDX-License-Identifier: LicenseRef-ABPM
/** Kiosk (`/kiosk/<slug>/`) instaluje się jako osobna aplikacja strony: jej manifest, nazwa i ikona zastępują te
 *  z XBPM. Wywoływane przed pierwszym renderem, żeby przeglądarka nie zaproponowała instalacji całego XBPM. */

function tag(selector: string, create: () => HTMLElement): HTMLElement {
  return document.head.querySelector<HTMLElement>(selector) ?? document.head.appendChild(create());
}

function link(rel: string, href: string): void {
  tag(`link[rel="${rel}"]`, () => Object.assign(document.createElement("link"), { rel })).setAttribute("href", href);
}

export const kioskManifest = (slug: string) => `/api/kiosk/${slug}/manifest.webmanifest`;

export function kioskSlug(path: string): string {
  return /^\/kiosk\/([A-Za-z0-9_-]+)/.exec(path)?.[1] ?? "";
}

export function applyKioskHead(slug: string, app?: { name: string; icon: string }): void {
  link("manifest", kioskManifest(slug));
  if (!app) return;
  document.title = app.name;
  link("apple-touch-icon", app.icon);
  link("icon", app.icon);
  tag('meta[name="apple-mobile-web-app-title"]', () => Object.assign(document.createElement("meta"), { name: "apple-mobile-web-app-title" })).setAttribute("content", app.name);
}

/** Service worker z węższym zakresem niż główny: komunikat o braku sieci przy starcie tabletu. */
export function registerKioskWorker(): void {
  navigator.serviceWorker?.register("/kiosk-sw.js", { scope: "/kiosk/" }).catch(() => undefined);
}
