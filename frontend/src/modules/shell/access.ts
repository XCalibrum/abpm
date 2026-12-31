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
  // rekordy obiektów mają własne uprawnienia, osobne od definicji
  [/^\/config\/objects\/[^/]+\/data(\/|$)/, "record.view"],
  // tworzenie, import i publikowanie wymagają zmiany, samo wejście do listy i karty tylko podglądu
  [/^\/config\/(objects|pages)\/(new|[^/]+\/publish|folders\/new)(\/|$)/, "object.manage"],
  [/^\/config\/services\/(new|new-broker|import)(\/|$)/, "service.manage"],
  [/^\/config\/mcp\/(import|folders\/new)(\/|$)/, "mcp.manage"],
  [/^\/config\/credentials\/folders\/new(\/|$)/, "credential.manage"],
  [/^\/config\/skills\/folders\/new(\/|$)/, "skill.manage"],
  [/^\/config\/knowledge\/folders\/new(\/|$)/, "skill.manage"],
  [/^\/config\/sharing\/(new|[^/]+\/edit)(\/|$)/, "sharing.manage"],
  // podgląd przebiegu z Dziennika na żywo
  [/^\/live\/run\//, ["monitor.view", "audit.read"]],
];

const ITEMS = NAV_GROUPS.flatMap((g) => g.items);

/**
 * Co trzeba mieć, żeby na ekranie cokolwiek zmieniać (tak samo sprawdza serwer). Bez tego ekran jest tylko do
 * oglądania: przycisków dodawania, edycji, importu i usuwania nie ma. Pierwsza pasująca reguła wygrywa.
 */
const WRITE: [RegExp, Requirement][] = [
  [/^\/config\/objects\/[^/]+\/data(\/|$)/, "record.manage"],
  [/^\/config\/knowledge\/(relations|[^/]+\/(relations|documents))(\/|$)/, "agent.run"],
  [/^\/config\/(skills|knowledge)(\/|$)/, "skill.manage"],
  [/^\/config\/services(\/|$)/, "service.manage"],
  [/^\/config\/credentials(\/|$)/, "credential.manage"],
  [/^\/config\/mcp(\/|$)/, "mcp.manage"],
  // wyzwalacze stron zmienia też autor obiektów
  [/^\/config\/triggers(\/[^/]+|\/folders\/[^/]+)?\/?$/, ["trigger.manage", "object.manage"]],
  [/^\/config\/(objects|pages)(\/|$)/, "object.manage"],
  [/^\/config\/sharing(\/|$)/, "sharing.manage"],
  [/^\/guides(\/|$)/, "guide.manage"],
  [/^\/agents\/?$/, "agent.manage"],
  [/^\/processes\/?$/, "process.manage"],
];

export function writeRequiredFor(pathname: string): Requirement | undefined {
  return WRITE.find(([pattern]) => pattern.test(pathname))?.[1];
}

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
