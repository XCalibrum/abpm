// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useState } from "react";
import { api } from "@/shared/api";
import type { Operation, ServiceItem } from "./servicesApi";

/** Systemy z dodatków (np. bazy danych): usługa `format: "connector"`, z którą rozmawia się zapytaniami. */

export type Localized = Record<string, string>;
export type QueryLanguage = "sql" | "json" | "command";

export interface ConnectorField {
  key: string;
  label: Localized;
  type: "text" | "number" | "boolean" | "choice";
  required?: boolean;
  default?: string | number | boolean;
  choices?: { value: string; label: Localized }[];
  hint?: Localized;
  multiline?: boolean;
}

export interface CatalogCommand {
  key: string;
  label: Localized;
  hint: Localized;
  language: QueryLanguage | "text";
  default: string;
  custom: string;
}

export interface Connector {
  id: string;
  label: Localized;
  language: QueryLanguage;
  example: string;
  /** słowa języka do podpowiedzi w edytorze */
  keywords: string[];
  /** polecenia, które naprawdę idą do systemu przy liście tabel i przy kolumnach tabeli */
  commands?: { resources: string[]; describe: string[] };
  /** polecenia listy tabel i kolumn, które administrator zmienia w Ustawieniach (`custom` puste = domyślne) */
  catalog?: CatalogCommand[];
  /** instrukcja dla pomocy AI: domyślna i zmieniona w Ustawieniach (puste = domyślna) */
  guide?: Localized;
  guide_custom?: string;
  fields: ConnectorField[];
  credentials: string[];
  credential_required: boolean;
}

export type Options = Record<string, string | number | boolean>;

export interface QueryCheck {
  ok: boolean;
  problems: { message: string; line: number | null; column: number | null }[];
  read_only: boolean;
  params: string[];
  formatted: string;
}

export interface QueryResult {
  columns: { name: string; type: string }[];
  rows: Record<string, unknown>[];
  row_count: number;
  truncated: boolean;
  affected?: number;
}

export const isConnector = (svc: Pick<ServiceItem, "format"> | null | undefined): boolean => svc?.format === "connector";
export const say = (text: Localized | undefined, locale: string): string => text?.[locale] ?? text?.en ?? text?.pl ?? "";

/** Włączone systemy. `null` = jeszcze nie wczytane, błąd = pusta lista (usługa i tak się otworzy). */
export function useConnectors(): Connector[] | null {
  const [found, setFound] = useState<Connector[] | null>(null);
  useEffect(() => {
    let alive = true;
    api<{ items: Connector[] }>("/services/connectors").then(
      (r) => alive && setFound(r.items),
      () => alive && setFound([]),
    );
    return () => {
      alive = false;
    };
  }, []);
  return found;
}

/** Wartości pól z domyślnymi. */
export const withDefaults = (fields: ConnectorField[], given: Options = {}): Options => ({
  ...Object.fromEntries(fields.filter((f) => f.default !== undefined).map((f) => [f.key, f.default!])),
  ...given,
});

export const isComplete = (fields: ConnectorField[], value: Options): boolean => fields.every((f) => !f.required || (value[f.key] !== undefined && value[f.key] !== ""));

/** Nazwa działania operacji na liście usługi. */
export const queryBadge = (op: Operation): string => (op.query?.mode === "catalog" ? "svc.query.badge.catalog" : op.read_only ? "svc.query.badge.read" : "svc.query.badge.write");
