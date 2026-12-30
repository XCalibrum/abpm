// SPDX-License-Identifier: LicenseRef-ABPM
import { createContext, useContext, useLayoutEffect, type ReactNode } from "react";
import { createPortal } from "react-dom";

/** Miejsce w nagłówku ekranu (`Page`) na strony listy głównej, po lewej od akcji. */
export const HeaderPagerSlot = createContext<{ slot: HTMLElement | null; register: () => () => void } | null>(null);

/** Przenosi strony listy głównej do nagłówka ekranu. Poza `Page` zostawia je tam, gdzie są. */
export function HeaderPager({ children }: { children: ReactNode }) {
  const header = useContext(HeaderPagerSlot);
  const register = header?.register;
  useLayoutEffect(() => register?.(), [register]);
  if (!header) return <>{children}</>;
  return header.slot ? createPortal(children, header.slot) : null;
}
