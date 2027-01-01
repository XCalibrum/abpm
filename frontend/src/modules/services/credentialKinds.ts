// SPDX-License-Identifier: LicenseRef-ABPM
import type { AuditInfo } from "@/modules/design_system";
/**
 * Rodzaje poświadczeń (zgodne z backendem A06 `KINDS`) z ludzkimi etykietami pól.
 * Użytkownik wybiera rodzaj, nie wpisuje nazw pól.
 */

export type CredentialKind = "api_key" | "bearer" | "basic" | "key_pair" | "oauth2_client_credentials" | "oauth2_jwt" | "oauth2_browser" | "sigv4";

export interface KindField {
  key: string;
  labelKey: string;
  secret: boolean;
  /** pole widoczne tylko w widoku zaawansowanym (ma rozsądną wartość domyślną) */
  advanced?: boolean;
  /** pole ma wartość domyślną po stronie serwera, więc nie jest wymagane do minimalnego ustawienia */
  optional?: boolean;
  type?: "text" | "password" | "url" | "pem";
  /** pole wyboru z listy (przyciski) zamiast tekstu; pierwsza wartość jest domyślna */
  choices?: string[];
}

export const KIND_ORDER: CredentialKind[] = ["api_key", "bearer", "basic", "key_pair", "oauth2_client_credentials", "oauth2_jwt", "oauth2_browser", "sigv4"];

/** Logowanie w przeglądarce: wartości idą do `/credentials/oauth/start`, nie do sekretu i meta. */
export const BROWSER_ADDRESS: KindField[] = [
  { key: "url", labelKey: "cred.field.resource_url", secret: false, type: "url" },
  { key: "scope", labelKey: "cred.field.scope", secret: false, optional: true },
];
/** Własna aplikacja zarejestrowana u dostawcy (Meta, Google i inni): bez adresu systemu, wszystko podaje użytkownik. */
export const BROWSER_OWN: KindField[] = [
  { key: "authorization_url", labelKey: "cred.field.authorization_url", secret: false, type: "url" },
  { key: "token_url", labelKey: "cred.field.token_url", secret: false, type: "url" },
  { key: "client_id", labelKey: "cred.field.client_id", secret: true },
  { key: "client_secret", labelKey: "cred.field.client_secret", secret: true, type: "password", optional: true },
  { key: "scope", labelKey: "cred.field.scope", secret: false, optional: true },
];
/** Potrzebne tylko przy edycji szablonu bez sekretu: dane klienta do pierwszego logowania. */
export const BROWSER_MANUAL: KindField[] = BROWSER_OWN.filter((f) => f.key === "client_id" || f.key === "client_secret");

/** Zapisane logowanie w przeglądarce (też szablon z paczki): adresy i zakresy edytuje się jak zwykłe ustawienia. */
export const BROWSER_EDIT: KindField[] = [
  { key: "resource_url", labelKey: "cred.field.resource_url", secret: false, type: "url" },
  { key: "authorization_url", labelKey: "cred.field.authorization_url", secret: false, type: "url" },
  { key: "token_url", labelKey: "cred.field.token_url", secret: false, type: "url" },
  { key: "scope", labelKey: "cred.field.scope", secret: false, optional: true },
];

export const KIND_FIELDS: Record<CredentialKind, KindField[]> = {
  oauth2_browser: [],
  sigv4: [
    { key: "access_key_id", labelKey: "cred.field.access_key_id", secret: true },
    { key: "secret_access_key", labelKey: "cred.field.secret_access_key", secret: true, type: "password" },
    { key: "session_token", labelKey: "cred.field.session_token", secret: true, type: "password", optional: true },
    { key: "region", labelKey: "cred.field.region", secret: false },
    { key: "service", labelKey: "cred.field.service", secret: false },
    { key: "path_encoding", labelKey: "cred.field.path_encoding", secret: false, advanced: true, choices: ["double", "single"] },
  ],
  api_key: [
    { key: "value", labelKey: "cred.field.value", secret: true, type: "password" },
    { key: "location", labelKey: "cred.field.key_location", secret: false, choices: ["header", "query"] },
    { key: "name", labelKey: "cred.field.header_name", secret: false, optional: true },
  ],
  bearer: [{ key: "token", labelKey: "cred.field.token", secret: true, type: "password" }],
  basic: [
    { key: "username", labelKey: "cred.field.username", secret: true },
    { key: "password", labelKey: "cred.field.password", secret: true, type: "password" },
  ],
  key_pair: [
    { key: "username", labelKey: "cred.field.username", secret: true },
    { key: "private_key", labelKey: "cred.field.private_key", secret: true, type: "pem" },
    { key: "passphrase", labelKey: "cred.field.passphrase", secret: true, type: "password", optional: true },
  ],
  oauth2_client_credentials: [
    { key: "client_id", labelKey: "cred.field.client_id", secret: true },
    { key: "client_secret", labelKey: "cred.field.client_secret", secret: true, type: "password" },
    { key: "token_url", labelKey: "cred.field.token_url", secret: false, type: "url" },
    { key: "client_auth", labelKey: "cred.field.client_auth", secret: false, choices: ["body", "basic"] },
    { key: "scope", labelKey: "cred.field.scope", secret: false, optional: true },
    { key: "audience", labelKey: "cred.field.audience", secret: false, optional: true },
  ],
  oauth2_jwt: [
    { key: "client_id", labelKey: "cred.field.client_id", secret: true },
    { key: "private_key", labelKey: "cred.field.private_key", secret: true, type: "pem" },
    { key: "token_url", labelKey: "cred.field.token_url", secret: false, type: "url" },
    { key: "grant", labelKey: "cred.field.grant", secret: false, choices: ["client_assertion", "jwt_bearer"] },
    { key: "scope", labelKey: "cred.field.scope", secret: false, optional: true },
    { key: "algorithm", labelKey: "cred.field.algorithm", secret: false, advanced: true, choices: ["RS256", "PS256", "ES256"] },
    { key: "key_id", labelKey: "cred.field.key_id", secret: false, advanced: true, optional: true },
    { key: "audience", labelKey: "cred.field.jwt_audience", secret: false, advanced: true, optional: true },
    { key: "subject", labelKey: "cred.field.subject", secret: false, advanced: true, optional: true },
  ],
};

export interface Credential extends AuditInfo {
  id: string;
  visibility?: "private" | "public";
  name: string;
  kind: CredentialKind;
  folder_id?: string | null;
  meta: Record<string, string>;
  has_secret: boolean;
  /** logowanie w przeglądarce: czy jest zapisany token (po odłączeniu false); inne rodzaje: null */
  connected?: boolean | null;
  created_at: string;
  rotated_at: string | null;
  used_by?: string[];
  /** adres widoku dla kolejnych pozycji `used_by` (null = brak widoku) */
  used_to?: (string | null)[];
}
