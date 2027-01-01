// SPDX-License-Identifier: LicenseRef-ABPM
/** Klient API: jednolity format błędów (komunikat ludzki + lista problemów). Źródło: xbpm `shared/api.ts`. */

import { getLocale, hasKey, t } from "./i18n";
import { isTrackedSave, saveFinished, saveStarted } from "./saveStatus";

export interface ApiIssue {
  code: string;
  message: string;
  path: string;
  params?: Record<string, unknown>;
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly issues: ApiIssue[];
  readonly technical?: string;

  constructor(status: number, code: string, message: string, issues: ApiIssue[] = [], technical?: string) {
    super(message);
    this.status = status;
    this.code = code;
    this.issues = issues;
    this.technical = technical;
  }
}

let apiRoot = "/api";

/** Paczka strony na zewnętrznym serwerze woła XBPM (albo most) pod pełnym adresem. */
export const setApiRoot = (root: string) => {
  apiRoot = root;
};
/** Adres do `src` i `href`, które omijają `api()`. */
export const apiUrl = (path: string) => `${apiRoot}${path}`;

/** Zdarzenie okna: serwer odpowiedział 401 `auth.required` (brak albo koniec sesji). */
export const UNAUTHORIZED_EVENT = "abpm:unauthorized";

/** Zdarzenie okna: żądanie nie dotarło do naszego API (`detail.write` = próbowało coś zapisać). Słucha `ServerGuard`. */
export const UNREACHABLE_EVENT = "abpm:unreachable";

export interface RequestOptions {
  method?: string;
  body?: unknown;
  signal?: AbortSignal;
  /** Klucz i18n opisujący, co robi żądanie (np. `save.read`); ośmiornica zapisu pokaże go zamiast ogólnego „Zapisane!”. */
  note?: string;
  /** dodatkowe nagłówki (np. sesja gościa publicznego formularza) */
  headers?: Record<string, string>;
}

/** Komunikat dla człowieka: z serwera albo z klucza i18n (np. `errors.network`). */
export function humanMessage(err: unknown): string {
  if (err instanceof Error) return hasKey(err.message) ? t(err.message) : err.message;
  return t("errors.generic");
}

let reads = 0;
/** Ile odczytów czeka na odpowiedź. Czat na ekranie czeka na zero, zanim odczyta listę po jej przestawieniu. */
export const pendingReads = () => reads;

/** Każde żądanie zmieniające dane jest zgłaszane do ośmiornicy zapisu (róg ekranu). */
export async function api<T>(path: string, opts: RequestOptions = {}): Promise<T> {
  if (!isTrackedSave(opts.method ?? "GET", path)) return request<T>(path, opts);
  saveStarted(opts.note);
  try {
    const result = await request<T>(path, opts);
    saveFinished();
    return result;
  } catch (err) {
    // przerwane żądanie to nie błąd zapisu
    saveFinished((err as Error).name === "AbortError" ? undefined : humanMessage(err));
    throw err;
  }
}

function unreachable(status: number, method: string | undefined): ApiError {
  window.dispatchEvent(new CustomEvent(UNREACHABLE_EVENT, { detail: { write: (method ?? "GET") !== "GET" } }));
  return new ApiError(status, "network", "errors.network");
}

interface PathScope {
  headers: () => Record<string, string>;
  /** serwer mówi, że sesja gościa już nie działa */
  onExpired?: () => void;
}
const scopes = new Map<string, PathScope>();

/** Dodatkowe nagłówki dla wszystkich żądań pod podanym początkiem ścieżki (sesja gościa strony publicznej).
 *  Zwraca funkcję, która je wyłącza. */
export function scopeRequests(prefix: string, scope: PathScope): () => void {
  scopes.set(prefix, scope);
  return () => {
    if (scopes.get(prefix) === scope) scopes.delete(prefix);
  };
}

async function request<T>(path: string, opts: RequestOptions): Promise<T> {
  // sesja w ciasteczku HttpOnly (ten sam adres), więc nagłówek Authorization nie jest potrzebny
  const scope = [...scopes].find(([prefix]) => path.startsWith(prefix))?.[1];
  const headers: Record<string, string> = { Accept: "application/json", "Accept-Language": getLocale(), ...scope?.headers(), ...opts.headers };
  let body: BodyInit | undefined;
  if (opts.body instanceof FormData) body = opts.body;
  else if (opts.body !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(opts.body);
  }
  let res: Response;
  const read = (opts.method ?? "GET") === "GET";
  if (read) reads += 1;
  try {
    res = await fetch(apiUrl(path), { method: opts.method ?? "GET", headers, body, signal: opts.signal });
  } catch (err) {
    if ((err as Error).name === "AbortError") throw err;
    throw unreachable(0, opts.method);
  } finally {
    if (read) reads -= 1;
  }
  if (res.status === 204) return undefined as T;
  const data: unknown = await res.json().catch(() => null);
  if (!res.ok) {
    // brak JSON-a z błędem = nie odpowiada nasze API (np. proxy deweloperskie przy zatrzymanym serwerze)
    // `api_unavailable` to odpowiedź proxy węzłów (scripts/proxy.mjs), gdy żaden węzeł nie działa
    const down = data === null ? res.status === 500 || res.status === 502 || res.status === 503 || res.status === 504 : (data as { error?: { code?: string } }).error?.code === "api_unavailable";
    if (down) throw unreachable(res.status, opts.method);
    if ((data as { error?: { code?: string } } | null)?.error?.code === "guests.required") scope?.onExpired?.();
    const e = (data as { error?: Partial<ApiError> & { issues?: ApiIssue[] } } | null)?.error;
    // sesja wygasła albo jej brak: shell pokazuje logowanie (samo logowanie błędne zostaje błędem formularza)
    if (res.status === 401 && e?.code === "auth.required" && path !== "/auth/login") window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
    throw new ApiError(res.status, e?.code ?? "http_error", e?.message ?? "errors.generic", e?.issues ?? [], e?.technical);
  }
  return data as T;
}

export interface Page<T> {
  items: T[];
  total: number;
}
