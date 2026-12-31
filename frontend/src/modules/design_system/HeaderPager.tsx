// SPDX-License-Identifier: LicenseRef-ABPM
import { createContext, useContext, useLayoutEffect, type ReactNode } from "react";
import { createPortal } from "react-dom";

/** Miejsce w nagłówku ekranu (`Page`) na strony listy głównej, po lewej od akcji. */
type Slot = { slot: HTMLElement | null; register: () => () => void } | null;
export const HeaderPagerSlot = createContext<Slot>(null);
/** Miejsce w nagłówku ekranu na pasek liter listy głównej, wyrównany do lewej. */
export const HeaderLettersSlot = createContext<Slot>(null);

/** Przenosi strony listy głównej do nagłówka ekranu. Poza `Page` zostawia je tam, gdzie są. */
export function HeaderPager({ children }: { children: ReactNode }) {
  return useHeaderPortal(useContext(HeaderPagerSlot), children);
}

/** Jak `HeaderPager`, dla paska liter po lewej stronie nagłówka. */
export function HeaderLetters({ children }: { children: ReactNode }) {
  return useHeaderPortal(useContext(HeaderLettersSlot), children);
}

function useHeaderPortal(header: Slot, children: ReactNode) {
  const register = header?.register;
  useLayoutEffect(() => register?.(), [register]);
  if (!header) return <>{children}</>;
  return header.slot ? createPortal(children, header.slot) : null;
}
