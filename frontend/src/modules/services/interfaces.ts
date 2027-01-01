// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useState } from "react";
import { api } from "@/shared/api";
import { isBroker } from "./BrokerPages";
import { isConnector, type Localized } from "./connectors";
import type { Operation, ServiceItem } from "./servicesApi";

/** Interfejs obiektu zewnętrznego: operacje zwykłej usługi przypisane do metod, których wymaga obiekt zewnętrzny. */

export interface ObjectMethod {
  key: string;
  label: Localized;
  hint: Localized;
  required: boolean;
  /** metoda czyta, więc pasuje do niej tylko operacja „Tylko odczyt” */
  reads: boolean;
  /** wolno powiedzieć, że ten system jej nie ma */
  skippable: boolean;
  /** ma strony */
  paged: boolean;
  /** ma pola, po których wyszukuje */
  filters: boolean;
}

export type FilterOp = "eq" | "ne" | "contains" | "gt" | "gte" | "lt" | "lte" | "text";
export const FILTER_OPS: FilterOp[] = ["eq", "contains", "gt", "gte", "lt", "lte", "ne", "text"];
export interface SearchFilter {
  field: string;
  op: FilterOp;
  arg: string;
}
export type Paging = "" | "none" | "page" | "offset" | "cursor";

/** Operacja w roli metody. Puste pola serwer ustala sam. */
export interface Binding {
  operation?: string;
  unsupported?: boolean;
  key_arg?: string;
  path?: string;
  body?: string;
  args?: Record<string, string | number | boolean>;
  paging?: Paging;
  page_arg?: string;
  size_arg?: string;
  filters?: SearchFilter[];
}

export interface InterfaceSpec {
  name: string;
  /** pole rekordu z identyfikatorem */
  key: string;
  methods: Record<string, Binding>;
}
export interface ObjectInterface extends InterfaceSpec {
  id: string;
  ready: boolean;
  /** metoda albo `key` → czego brakuje */
  problems: Record<string, string>;
}
export type Guess = Pick<Binding, "paging" | "page_arg" | "size_arg" | "filters">;
export interface Suggestions {
  items: { name: string; methods: Record<string, Binding> }[];
  guesses: Record<string, Guess>;
}
export interface TriedInterface {
  columns: { name: string; type: string }[];
  key: string[];
}

/** System z dodatku ma tabele sam z siebie, a broker tylko wysyła. */
export const canHaveInterface = (svc: ServiceItem): boolean => !isConnector(svc) && !isBroker(svc);

/** Metody z włączonego dodatku. `null` = jeszcze nie wczytane, pusta lista = dodatek nie działa. */
export function useObjectMethods(): ObjectMethod[] | null {
  const [found, setFound] = useState<ObjectMethod[] | null>(null);
  useEffect(() => {
    let alive = true;
    api<{ methods: ObjectMethod[] }>("/services/object-interface").then(
      (r) => alive && setFound(r.methods),
      () => alive && setFound([]),
    );
    return () => void (alive = false);
  }, []);
  return found;
}

export const openParams = (op: Operation) => op.params.filter((p) => p.fixed === undefined || p.fixed === null);

/** Metoda bez decyzji: ani operacji, ani „ten system tego nie ma”. */
export const undecided = (m: ObjectMethod, bound: Binding | undefined): boolean => m.required && !bound?.operation && !(m.skippable && bound?.unsupported);

/** Propozycja uzupełnia tylko puste metody, więc nie zmienia niczego, co ktoś już wybrał. */
export function fillFrom(methods: Record<string, Binding>, listOperation: string, seen: Suggestions | null): Record<string, Binding> {
  const group = seen?.items.find((g) => g.methods.list?.operation === listOperation);
  const out = { ...methods };
  for (const [key, bound] of Object.entries(group?.methods ?? {})) if (key !== "list" && !out[key]?.operation && !out[key]?.unsupported) out[key] = bound;
  return out;
}
