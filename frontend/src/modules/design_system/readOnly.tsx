// SPDX-License-Identifier: LicenseRef-ABPM
import { createContext, useContext, type ReactNode } from "react";

/**
 * Ekran tylko do oglądania: brakuje uprawnienia do zmiany. Przycisków, których serwer i tak by odmówił, nie pokazujemy.
 * Ustawia to powłoka aplikacji dla całego ekranu (`shell/access`), a czytają wspólne kontrolki.
 */
const ReadOnlyContext = createContext(false);

export const ReadOnlyProvider = ReadOnlyContext.Provider;
export const useReadOnly = () => useContext(ReadOnlyContext);

/** Przycisk albo fragment służący do zmiany: przy samym podglądzie nie ma go wcale. */
export function Editing({ children }: { children: ReactNode }) {
  return useReadOnly() ? null : <>{children}</>;
}
