// SPDX-License-Identifier: LicenseRef-ABPM
/** Kontrakt `web/public.js` dodatku: samodzielny moduł bez Reacta aplikacji. */
export interface PublicModule {
  mount: (element: HTMLElement, context: { api: string; token: string; locale: string }) => void | (() => void) | Promise<void | (() => void)>;
}

export const loadPublic = (url: string): Promise<PublicModule> => import(/* @vite-ignore */ url) as Promise<PublicModule>;
