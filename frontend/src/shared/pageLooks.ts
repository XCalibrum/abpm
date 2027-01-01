// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Styl graficzny generowanych stron: kreski, wykresy i karty, bez zmiany kolorów wykresów. Ustawienie systemowe
 * `ui.page_style` dla wszystkich stron, element „Style” strony może je wyłączyć i wybrać własny.
 */
import { createContext, useContext } from "react";

export const PAGE_LOOKS = ["plain", "aurora", "sketch", "neon", "gazette", "blocks"] as const;
export type PageLook = (typeof PAGE_LOOKS)[number];
export const PAGE_LOOK_KEY = "ui.page_style";

export const toPageLook = (value: unknown): PageLook => (PAGE_LOOKS.includes(value as PageLook) ? (value as PageLook) : "plain");

/** Styl strony, w której stoi element (poza `StyledFrame` zwykły). */
export const PageLookContext = createContext<PageLook>("plain");
export const usePageLook = () => useContext(PageLookContext);
