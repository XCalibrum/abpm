// SPDX-License-Identifier: LicenseRef-ABPM
import type { AuditInfo } from "@/modules/design_system";
import type { ObjectInterface } from "./interfaces";
/** Czy i jak da się cofnąć skutek operacji zapisu. */
export type EffectClass = "unknown" | "reversible" | "restorable" | "compensable" | "irreversible";
export const EFFECT_CLASSES: EffectClass[] = ["unknown", "reversible", "restorable", "compensable", "irreversible"];

export interface OperationSummary {
  name: string;
  title: string;
  method: string;
  path: string;
  protocol: "rest" | "soap" | "kafka" | "amqp" | "query";
  read_only: boolean;
}

export type BrokerKind = "kafka" | "rabbitmq";
/** Połączenie usługi brokera: TLS, CA w PEM i mechanizm SASL dla loginu Kafki. */
export interface BrokerSettings {
  kind: BrokerKind;
  tls: boolean;
  ca_pem?: string | null;
  sasl_mechanism: string;
}
/** Dokąd operacja brokera publikuje: temat Kafki albo exchange i routing key RabbitMQ. */
export interface BrokerTarget {
  topic: string;
  exchange: string;
  routing_key: string;
  key_field: string;
  headers: Record<string, string>;
}

/** Środowiska usługi w kolejności od pierwszego testu do produkcji. */
export const ENVIRONMENTS = ["test", "integration", "preproduction", "production"] as const;
export type Environment = (typeof ENVIRONMENTS)[number];

export interface ServiceEnvironment {
  base_url: string | null;
  credential_id: string | null;
  /** aktywne środowisko da się wywołać, brak = aktywne, gdy ma adres */
  enabled?: boolean;
  /** pola połączenia usługi systemu z dodatku, z nich wynika `base_url` */
  options?: Record<string, string | number | boolean>;
}

export interface MockExample {
  name: string;
  status: number;
  body: unknown;
  when_field: string;
  when_equals: string;
}

export interface ServiceSettings {
  active_environment: Environment;
  mock?: boolean;
  /** Wybrany przykład MOCK per operacja (pusty = wg reguły albo pierwszy). */
  mock_active?: Record<string, string>;
  /** „Dane z zewnątrz”: odpowiedzi niosą treść spoza firmy (raport pochodzenia, A46). */
  external_data?: boolean;
  /** stałe nagłówki każdego żądania usługi */
  headers?: Record<string, string>;
  environments: Record<Environment, ServiceEnvironment>;
  /** tylko usługa brokera (format `kafka` albo `rabbitmq`) */
  broker?: BrokerSettings;
  /** tylko usługa systemu z dodatku (format `connector`): `<dodatek>.<rodzaj>` */
  connector?: string;
}

export interface ImportPreview {
  format: "openapi" | "swagger2" | "wsdl" | "manual";
  title: string;
  base_url: string;
  operations: OperationSummary[];
  total: number;
  skipped: string[];
  truncated: boolean;
}

export interface ControlArg {
  path: string;
  guessed: string | null;
  control: boolean;
}

export interface Operation extends OperationSummary {
  description: string;
  enabled: boolean;
  /** stałe nagłówki operacji (nadpisują nagłówki usługi) */
  headers?: Record<string, string>;
  input_schema: Record<string, unknown>;
  params: { name: string; /** etykieta dla ludzi (serwer liczy ją z opisu albo nazwy, gdy pusta) */ label?: string; location: "path" | "query" | "header" | "bind"; required: boolean; description: string; schema: Record<string, unknown>; style?: "repeat" | "csv"; fixed?: unknown }[];
  body_schema: Record<string, unknown> | null;
  body_required: boolean;
  response_schema: Record<string, unknown> | null;
  response_example: unknown;
  error_schema: Record<string, unknown> | null;
  error_example: unknown;
  mock_examples?: MockExample[];
  effect_class?: EffectClass;
  /** poprawki argumentów sterujących (ścieżka → czy steruje) */
  control?: Record<string, boolean>;
  /** argumenty ze schematu: co zgaduje serwer i co obowiązuje po poprawkach */
  control_args?: ControlArg[];
  /** poczekalnia w minutach, 0 = wyłączona */
  hold_minutes?: number;
  /** Ważność odczytu w sekundach (0 = wyłączone, tylko operacja odczytu). */
  fresh_seconds?: number;
  broker?: BrokerTarget | null;
  /** zapytanie usługi systemu z dodatku */
  query?: { mode: "saved" | "free" | "catalog"; text: string; max_rows: number } | null;
}

export interface ServiceItem extends AuditInfo {
  id: string;
  visibility?: "private" | "public";
  name: string;
  base_url: string;
  format: string;
  source_url: string | null;
  credential_id: string | null;
  folder_id?: string | null;
  settings: ServiceSettings;
  timeout_seconds: number;
  operation_count: number;
  enabled_count: number;
  operations?: Operation[];
  /** interfejsy obiektów zewnętrznych (dodatek Analyst) */
  interfaces?: ObjectInterface[];
}

/** Odczyty operacji z czasem ważności: ile obsłużył wcześniejszy wynik (`hits`), a ile usługa (`reads`). */
export interface TraceCounter {
  operation: string;
  hits: number;
  reads: number;
}

export interface TestResult {
  ok: boolean;
  message: string;
  status: number | null;
  latency_ms: number | null;
}

export type DefinitionSource = { text: string } | { url: string };

export function hostOf(url: string): string {
  try {
    return new URL(url).host;
  } catch {
    return url;
  }
}

export interface ServiceTemplate {
  id: string;
  title: string;
  description: string;
  base_url: string;
  operations: number;
}
