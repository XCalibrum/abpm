// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useState } from "react";

/**
 * Zapytanie CSS (`min-width: …`) jako stan. Bez `matchMedia` (jsdom, stare przeglądarki) zwraca ``fallback``,
 * więc układ szeroki jest domyślny, a testy nie muszą niczego podmieniać.
 */
export function useMediaQuery(query: string, fallback = true): boolean {
  const read = () => (typeof window !== "undefined" && typeof window.matchMedia === "function" ? window.matchMedia(query).matches : fallback);
  const [matches, setMatches] = useState(read);
  useEffect(() => {
    if (typeof window.matchMedia !== "function") return;
    const mql = window.matchMedia(query);
    const onChange = () => setMatches(mql.matches);
    onChange();
    mql.addEventListener("change", onChange);
    return () => mql.removeEventListener("change", onChange);
  }, [query]);
  return matches;
}
