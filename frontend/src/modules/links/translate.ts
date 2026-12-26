// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Tłumaczenie ścieżki kanonicznej na zdanie i z powrotem (czyste funkcje, tabela w `routes.ts`). Zapytanie i hash
 * nie są ruszane: tłumaczy się tylko ścieżka, segment po segmencie.
 */
import { ROUTES, type Kind, type RouteEntry, type Sentences } from "./routes";

export type Lang = "pl" | "en";

export interface Ref {
  kind: Kind;
  id: string;
}

/** Skrót do rozwiązania przez serwer. */
export interface PendingRef {
  kind: Kind;
  ref: string;
}

/** Co już wiemy o elementach (nazwy i skróty z serwera). */
export interface Names {
  /** segment adresu „nazwa-skrót” albo `null`, gdy element nieznany */
  segment(kind: Kind, id: string): string | null;
  editable(kind: Kind, id: string): boolean | undefined;
  parent(kind: Kind, id: string, param: string): string | undefined;
  /** pełny identyfikator po skrócie albo po samym identyfikatorze rekordu bez obiektu */
  id(kind: Kind, ref: string): string | undefined;
}

export const EMPTY_NAMES: Names = { segment: () => null, editable: () => undefined, parent: () => undefined, id: () => undefined };

const UUID = "[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}";
const FULL_ID = new RegExp(`(?:^|-)(${UUID})$`);
const SHORT_ID = /(?:^|-)([0-9a-f]{8,32})$/;
const IS_UUID = new RegExp(`^${UUID}$`);

const SPECIAL: Record<string, string> = { ł: "l", Ł: "l", ø: "o", Ø: "o", đ: "d", Đ: "d", ß: "ss", æ: "ae", Æ: "ae", œ: "oe", Œ: "oe" };
export const MAX_SLUG = 60;

/** Nazwa jako fragment adresu: małe litery bez znaków diakrytycznych, myślniki, skrócona na granicy słowa. */
export function slug(name: string): string {
  const plain = name
    .replace(/[łŁøØđĐßæÆœŒ]/g, (c) => SPECIAL[c] ?? c)
    .normalize("NFD")
    .replace(/\p{M}/gu, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
  if (plain.length <= MAX_SLUG) return plain;
  const cut = plain.slice(0, MAX_SLUG + 1);
  const at = cut.lastIndexOf("-");
  return (at > MAX_SLUG / 2 ? cut.slice(0, at) : plain.slice(0, MAX_SLUG)).replace(/-+$/, "");
}

const split = (path: string): string[] => path.replace(/^\/+|\/+$/g, "").split("/").filter(Boolean);

/** Parametry, gdy segmenty pasują do wzorca; `null`, gdy nie. */
function match(pattern: string, segments: string[]): Record<string, string> | null {
  const parts = split(pattern);
  if (parts.length !== segments.length) return null;
  const params: Record<string, string> = {};
  for (let i = 0; i < parts.length; i++) {
    const part = parts[i]!;
    if (part.startsWith(":")) params[part.slice(1)] = segments[i]!;
    else if (part !== segments[i]) return null;
  }
  return params;
}

const fill = (pattern: string, params: Record<string, string>): string => `/${split(pattern).map((p) => (p.startsWith(":") ? params[p.slice(1)]! : p)).join("/")}`;

const literals = (pattern: string) => split(pattern).filter((p) => !p.startsWith(":")).length;

/** Wpis kanoniczny pasujący do ścieżki: najbardziej dosłowny (jak w react-router). */
export function findRoute(pathname: string): { entry: RouteEntry; params: Record<string, string> } | null {
  const segments = split(pathname);
  let best: { entry: RouteEntry; params: Record<string, string> } | null = null;
  for (const entry of ROUTES) {
    const params = match(entry.route, segments);
    if (params && (!best || literals(entry.route) > literals(best.entry.route))) best = { entry, params };
  }
  return best;
}

/** Element, o którym jest zdanie: ostatni identyfikator w ścieżce kanonicznej. */
function subject(entry: RouteEntry, params: Record<string, string>): Ref | null {
  const names = Object.keys(params).filter((p) => entry.kinds[p]);
  const last = names[names.length - 1];
  return last ? { kind: entry.kinds[last]!, id: params[last]! } : null;
}

/** Identyfikatory elementów w ścieżce kanonicznej (o ich nazwy pytamy serwer). */
export function refsOf(pathname: string): Ref[] {
  const found = findRoute(pathname);
  if (!found) return [];
  return Object.entries(found.params)
    .filter(([name, value]) => found.entry.kinds[name] && IS_UUID.test(value))
    .map(([name, value]) => ({ kind: found.entry.kinds[name]!, id: value }));
}

/** Zdanie dla ścieżki kanonicznej. Ścieżka spoza tabeli wraca bez zmian. `want` dostaje każdy identyfikator. */
export function toSentence(pathname: string, lang: Lang, names: Names, want?: (ref: Ref) => void): string {
  const found = findRoute(pathname);
  if (!found) return pathname;
  const { entry, params } = found;
  const main = subject(entry, params);
  const readOnly = !!main && names.editable(main.kind, main.id) === false;
  let pattern: Sentences = (readOnly && entry.view) || entry;
  if (entry.compact && main) {
    // krótka forma tylko wtedy, gdy z samego elementu da się odtworzyć resztę ścieżki
    const complete = Object.entries(params).every(([name, value]) => split(entry.compact![lang]).includes(`:${name}`) || names.parent(main.kind, main.id, name) === value);
    if (complete && names.segment(main.kind, main.id) !== null) pattern = (readOnly && entry.compact.view) || entry.compact;
  }
  const shown: Record<string, string> = {};
  for (const [name, value] of Object.entries(params)) {
    const kind = entry.kinds[name];
    if (!kind || !IS_UUID.test(value)) {
      shown[name] = value;
      continue;
    }
    want?.({ kind, id: value });
    shown[name] = names.segment(kind, value) ?? value;
  }
  return fill(pattern[lang], shown);
}

interface Variant {
  entry: RouteEntry;
  pattern: string;
  compact: boolean;
}

/** Wszystkie zdania z tabeli (oba języki i warianty). */
export const VARIANTS: readonly Variant[] = ROUTES.flatMap((entry) => {
  const add = (s: Sentences | undefined, compact: boolean): Variant[] => (s ? [{ entry, pattern: s.pl, compact }, { entry, pattern: s.en, compact }] : []);
  return [...add(entry, false), ...add(entry.view, false), ...add(entry.compact, true), ...add(entry.compact?.view, true)];
});

export type Parsed = { canonical: string; pending?: undefined } | { canonical?: undefined; pending: PendingRef[] };

/** Ścieżka z paska adresu: zdanie (PL albo EN) daje ścieżkę kanoniczną, inne wracają bez zmian. */
export function parseAddress(pathname: string, names: Names): Parsed {
  const segments = split(pathname);
  for (const variant of VARIANTS) {
    const raw = match(variant.pattern, segments);
    if (!raw) continue;
    const { entry } = variant;
    const params: Record<string, string> = {};
    const pending: PendingRef[] = [];
    for (const [name, value] of Object.entries(raw)) {
      const kind = entry.kinds[name];
      const full = kind ? FULL_ID.exec(value) : null;
      const short = kind && !full ? SHORT_ID.exec(value) : null;
      if (full) params[name] = full[1]!;
      else if (short) {
        const id = names.id(kind!, short[1]!);
        if (id) params[name] = id;
        else pending.push({ kind: kind!, ref: short[1]! });
      } else params[name] = value;
    }
    if (variant.compact && pending.length === 0) {
      // brakujące parametry (np. obiekt rekordu) z tego, co serwer powiedział o elemencie
      const main = subject(entry, params)!;
      for (const part of split(entry.route)) {
        if (!part.startsWith(":") || params[part.slice(1)]) continue;
        const parent = names.parent(main.kind, main.id, part.slice(1));
        if (parent) params[part.slice(1)] = parent;
        else return { pending: [{ kind: main.kind, ref: main.id }] };
      }
    }
    return pending.length ? { pending } : { canonical: fill(entry.route, params) };
  }
  return { canonical: pathname };
}
