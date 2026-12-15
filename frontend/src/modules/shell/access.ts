// SPDX-License-Identifier: LicenseRef-ABPM
/** Kto co widzi: te same reguły dla menu, tras wpisanych ręcznie i odnośników w treści. Serwer i tak pilnuje dostępu. */
import { useCallback } from "react";
import { useCurrentUser } from "./CurrentUser";
import { NAV_GROUPS, type Requirement } from "./nav";

/** Trasy, które rządzą się inaczej niż pozycja menu o tym samym początku adresu (pierwsza pasująca wygrywa). */
const EXCEPTIONS: [RegExp, Requirement | undefined][] = [
  // rozmowa z agentem jest dla rozmawiających, nie tylko dla autorów agentów
  [/^\/agents\/[^/]+\/(chat|chats)(\/|$)/, "agent.run"],
  // lista agentów i procesów jest też dla uruchamiających (bez edycji), edytor tylko dla autorów
  [/^\/agents\/?$/, ["agent.manage", "agent.run"]],
  [/^\/processes\/?$/, ["process.manage", "process.run"]],
  [/^\/agents\//, "agent.manage"],
  [/^\/processes\//, "process.manage"],
  [/^\/runs\/new(\/|$)/, "process.run"],
  // przewodniki ogląda i wykonuje każdy, zakłada tylko autor
  [/^\/guides\/(new|folders)(\/|$)/, "guide.manage"],
  // odnośniki do dokumentów wiedzy stoją w odpowiedziach agentów
  [/^\/config\/knowledge\/[^/]+\/documents\//, undefined],
  // podgląd przebiegu z Dziennika na żywo
  [/^\/live\/run\//, ["monitor.view", "audit.read"]],
];

const ITEMS = NAV_GROUPS.flatMap((g) => g.items);

export function requiredFor(pathname: string): Requirement | undefined {
  const exception = EXCEPTIONS.find(([pattern]) => pattern.test(pathname));
  if (exception) return exception[1];
  return ITEMS.find((i) => pathname === i.to || pathname.startsWith(`${i.to}/`))?.permission;
}

/** `allows(wymaganie)` i `canOpen(adres)`. Bez użytkownika (testy komponentów poza `AuthGate`) nic nie ukrywamy. */
export function useAccess() {
  const { user, can } = useCurrentUser();
  const allows = useCallback(
    (need: Requirement | undefined) => !need || !user || (Array.isArray(need) ? need : [need]).some(can),
    [user, can],
  );
  const canOpen = useCallback((path: string) => allows(requiredFor(path.split(/[?#]/)[0] ?? path)), [allows]);
  return { allows, canOpen };
}
