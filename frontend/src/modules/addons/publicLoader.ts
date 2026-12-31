// SPDX-License-Identifier: LicenseRef-ABPM
/** Kontrakt `web/public.js` dodatku: samodzielny moduł bez Reacta aplikacji. */
export interface PublicContext {
  api: string;
  token: string;
  locale: string;
  /** klocek na stronie XBPM, a nie osobna strona */
  embedded?: boolean;
  /** stały klucz sesji gościa w tej karcie: token klocka jest nowy przy każdym otwarciu strony */
  session?: string;
}

export interface PublicModule {
  mount: (element: HTMLElement, context: PublicContext) => void | (() => void) | Promise<void | (() => void)>;
}

export const loadPublic = (url: string): Promise<PublicModule> => import(/* @vite-ignore */ url) as Promise<PublicModule>;
