// SPDX-License-Identifier: LicenseRef-ABPM
/** Adresy, których używają komponenty strony. W aplikacji to `/api/pages/…`, na stronie publicznej
 *  `/api/public-pages/<token>/…` i linki `/public/page/<token>`. */
import { createContext, useContext } from "react";
import { apiUrl } from "@/shared/api";
import { pagePath } from "./pagesApi";

export interface PageApi {
  isPublic: boolean;
  /** klucz sesji gościa w tej karcie: zdjęcia i filmy z rekordów pobiera wtedy skrypt, bo znacznik nie wyśle nagłówka */
  session?: string;
  /** baza API komponentów jednej strony (bez `/api`) */
  base: (pageId: string) => string;
  /** adres otwarcia strony z parametrami */
  link: (pageId: string, params: Record<string, string>) => string;
  /** adres zdjęcia z biblioteki pokazywanego przez element strony */
  image: (pageId: string, imageId: string) => string;
  /** adres podglądu rekordu z osi czasu */
  record: (pageId: string, componentId: string, recordId: string, params: Record<string, string>) => string;
}

const query = (params: Record<string, string>) => (Object.keys(params).length ? `?params=${encodeURIComponent(JSON.stringify(params))}` : "");

export const APP_PAGES: PageApi = {
  isPublic: false,
  base: (pageId) => `/pages/${pageId}`,
  link: pagePath,
  image: (_pageId, imageId) => apiUrl(`/images/${encodeURIComponent(imageId)}/file`),
  record: (pageId, componentId, recordId, params) => `/pages/${pageId}/records/${componentId}/${recordId}${query(params)}`,
};

/** `at` to początek linków: w aplikacji adres strony publicznej, w paczce na zewnętrznym serwerze pusty. */
export function publicPages(token: string, at = `/public/page/${token}`): PageApi {
  const link = (pageId: string, params: Record<string, string>, extra: Record<string, string> = {}) => {
    const used = Object.fromEntries(Object.entries(params).filter(([, v]) => v));
    const q = new URLSearchParams({ ...(Object.keys(used).length ? { params: JSON.stringify(used) } : {}), ...extra }).toString();
    return `${at}/${pageId}${q ? `?${q}` : ""}`;
  };
  return {
    isPublic: true,
    session: token,
    base: (pageId) => `/public-pages/${token}/pages/${pageId}`,
    image: (pageId, imageId) => apiUrl(`/public-pages/${token}/pages/${pageId}/images/${encodeURIComponent(imageId)}`),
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
    session: `kiosk-${slug}`,
    base: (pageId) => `/kiosk/${slug}/pages/${pageId}`,
    image: (pageId, imageId) => apiUrl(`/kiosk/${slug}/pages/${pageId}/images/${encodeURIComponent(imageId)}`),
    link,
    record: (pageId, componentId, recordId, params) => link(pageId, params, { record: `${componentId}:${recordId}` }),
  };
}

export const PageApiContext = createContext<PageApi>(APP_PAGES);
export const usePageApi = () => useContext(PageApiContext);
