// SPDX-License-Identifier: LicenseRef-ABPM
/** Adresy, których używają komponenty strony. W aplikacji to `/api/pages/…`, na stronie publicznej
 *  `/api/public-pages/<token>/…` i linki `/public/page/<token>`. */
import { createContext, useContext } from "react";
import { pagePath } from "./pagesApi";

export interface PageApi {
  isPublic: boolean;
  /** baza API komponentów jednej strony (bez `/api`) */
  base: (pageId: string) => string;
  /** adres otwarcia strony z parametrami */
  link: (pageId: string, params: Record<string, string>) => string;
  /** adres podglądu rekordu z osi czasu */
  record: (pageId: string, componentId: string, recordId: string, params: Record<string, string>) => string;
}

const query = (params: Record<string, string>) => (Object.keys(params).length ? `?params=${encodeURIComponent(JSON.stringify(params))}` : "");

export const APP_PAGES: PageApi = {
  isPublic: false,
  base: (pageId) => `/pages/${pageId}`,
  link: pagePath,
  record: (pageId, componentId, recordId, params) => `/pages/${pageId}/records/${componentId}/${recordId}${query(params)}`,
};

export function publicPages(token: string): PageApi {
  const link = (pageId: string, params: Record<string, string>, extra: Record<string, string> = {}) => {
    const used = Object.fromEntries(Object.entries(params).filter(([, v]) => v));
    const q = new URLSearchParams({ ...(Object.keys(used).length ? { params: JSON.stringify(used) } : {}), ...extra }).toString();
    return `/public/page/${token}/${pageId}${q ? `?${q}` : ""}`;
  };
  return {
    isPublic: true,
    base: (pageId) => `/public-pages/${token}/pages/${pageId}`,
    link,
    record: (pageId, componentId, recordId, params) => link(pageId, params, { record: `${componentId}:${recordId}` }),
  };
}

/** Kiosk (`/kiosk/<slug>/`): te same trasy co dla gości, z tokenem urządzenia w ciasteczku. */
export function kioskPages(slug: string): PageApi {
  const link = (pageId: string, params: Record<string, string>, extra: Record<string, string> = {}) => {
    const used = Object.fromEntries(Object.entries(params).filter(([, v]) => v));
    const q = new URLSearchParams({ ...(Object.keys(used).length ? { params: JSON.stringify(used) } : {}), ...extra }).toString();
    return `/kiosk/${slug}/${pageId}${q ? `?${q}` : ""}`;
  };
  return {
    isPublic: true,
    base: (pageId) => `/kiosk/${slug}/pages/${pageId}`,
    link,
    record: (pageId, componentId, recordId, params) => link(pageId, params, { record: `${componentId}:${recordId}` }),
  };
}

export const PageApiContext = createContext<PageApi>(APP_PAGES);
export const usePageApi = () => useContext(PageApiContext);
