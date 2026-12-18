// SPDX-License-Identifier: LicenseRef-ABPM
import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react";
import { savedLocally } from "@/shared/saveStatus";

/**
 * Globalny „Widok zaawansowany” (PLAN-REALIZACJI, zasada 5): jeden przełącznik w nagłówku.
 * Zaawansowane pola są ukryte, nie usunięte — moduły owijają je w `<AdvancedOnly>`.
 * Preferencja per przeglądarka (localStorage); po włączeniu logowania może trafić do profilu.
 */

const KEY = "abpm.advanced";

interface AdvancedViewValue {
  advanced: boolean;
  setAdvanced: (next: boolean) => void;
}

const Ctx = createContext<AdvancedViewValue>({ advanced: false, setAdvanced: () => undefined });

function read(): boolean {
  try {
    return localStorage.getItem(KEY) === "1";
  } catch {
    return false;
  }
}

export function AdvancedViewProvider({ children }: { children: ReactNode }) {
  const [advanced, setState] = useState(read);
  const setAdvanced = useCallback((next: boolean) => {
    setState(next);
    try {
      localStorage.setItem(KEY, next ? "1" : "0");
      savedLocally();
    } catch {
      /* preferencja tylko na tę sesję */
    }
  }, []);
  const value = useMemo(() => ({ advanced, setAdvanced }), [advanced, setAdvanced]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useAdvancedView(): AdvancedViewValue {
  return useContext(Ctx);
}

/**
 * Treść widoczna tylko w widoku zaawansowanym, lekko wyróżniona (tło i lewy pasek w kolorze pomarańczowym).
 * `inline` dla elementów w wierszu (etykiety, przyciski), domyślnie blok z odstępem między dziećmi.
 */
export function AdvancedOnly({ children, inline = false }: { children: ReactNode; inline?: boolean }) {
  const { advanced } = useAdvancedView();
  if (!advanced) return null;
  return inline ? (
    <span className="inline-flex min-w-0 items-center rounded bg-advanced/10 px-1 ring-1 ring-advanced/25" data-advanced>
      {children}
    </span>
  ) : (
    <div className="flex min-w-0 flex-col gap-3 rounded-md border-l-2 border-advanced/60 bg-advanced/5 px-3 py-2" data-advanced>
      {children}
    </div>
  );
}
