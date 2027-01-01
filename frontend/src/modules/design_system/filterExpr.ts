// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Wyrażenie filtra rekordów: drzewo grup I/LUB z warunkami `{field, op, value}` (ten sam format co backend,
 * `app/core/filter_expr.py`). Dawna płaska lista z `group` wczytuje się bez zmiany znaczenia.
 */

export type FilterOp = "eq" | "ne" | "gt" | "gte" | "lt" | "lte" | "contains";
export const FILTER_OPS: FilterOp[] = ["eq", "ne", "gt", "gte", "lt", "lte", "contains"];
/** Porównania z sensem dla typu pola (tekst nie bywa „mniejszy”), nieznany typ: wszystkie. */
export function opsFor(type?: string): FilterOp[] {
  switch (type) {
    case "number":
    case "date":
      return ["eq", "ne", "gt", "gte", "lt", "lte"];
    case "text":
    case "textarea":
    case "multi":
      return ["eq", "ne", "contains"];
    case "boolean":
    case "choice":
    case "reference":
    case "file":
      return ["eq", "ne"];
    default:
      return FILTER_OPS;
  }
}
/** Porównania bez wartości (reguły walidacji). */
export const UNARY_OPS: string[] = ["empty", "filled"];
export const MAX_DEPTH = 4;
export const MAX_CONDITIONS = 50;

export interface FilterCondition {
  field: string;
  op: FilterOp | string;
  value: unknown;
}

export interface FilterGroup {
  op: "and" | "or";
  items: FilterItem[];
}

export type FilterItem = FilterCondition | FilterGroup;

export const isGroup = (i: FilterItem): i is FilterGroup => "items" in i;

export const emptyFilter = (): FilterGroup => ({ op: "and", items: [] });

interface LegacyCondition extends FilterCondition {
  group?: number;
}

/** Drzewo albo dawna lista z `group` (ta sama liczba > 0 łączy warunki w LUB). */
export function toFilterTree(raw: unknown): FilterGroup {
  if (raw && typeof raw === "object" && !Array.isArray(raw) && "items" in raw) return raw as FilterGroup;
  if (!Array.isArray(raw)) return emptyFilter();
  const items: FilterItem[] = [];
  const groups = new Map<number, FilterGroup>();
  for (const r of raw as LegacyCondition[]) {
    const { group, ...cond } = r;
    if (group && group > 0) {
      let g = groups.get(group);
      if (!g) {
        g = { op: "or", items: [] };
        groups.set(group, g);
        items.push(g);
      }
      g.items.push(cond);
    } else {
      items.push(cond);
    }
  }
  return { op: "and", items };
}

export function conditionsOf(g: FilterGroup): FilterCondition[] {
  return g.items.flatMap((i) => (isGroup(i) ? conditionsOf(i) : [i]));
}

export function depthOf(g: FilterGroup): number {
  return 1 + Math.max(0, ...g.items.filter(isGroup).map(depthOf));
}

/** Kopia bez warunków bez pola i bez pustych grup (do zapisu). */
export function pruneFilter(g: FilterGroup): FilterGroup {
  const items: FilterItem[] = [];
  for (const i of g.items) {
    if (isGroup(i)) {
      const sub = pruneFilter(i);
      if (sub.items.length) items.push(sub);
    } else if (i.field) {
      items.push(i);
    }
  }
  return { op: g.op, items };
}

/** Krótkie symbole operatorów (w edytorze i opisie, zamiast słów). */
export const OP_SYMBOLS: Record<string, string> = { eq: "=", ne: "≠", gt: ">", gte: "≥", lt: "<", lte: "≤" };

/**
 * Wyrażenie czytelnym tekstem w jednej linii, np. „(Status = Nowe LUB Status = Otwarte) I Kwota > 1000”.
 * `words`: słowa łączników i operatora „zawiera” w języku interfejsu.
 */
export function describeFilter(
  g: FilterGroup,
  labelOf: (field: string) => string,
  valueText: (v: unknown) => string,
  words: { and: string; or: string; contains: string; missing: string; ops?: Record<string, string> },
): string {
  const cond = (c: FilterCondition) => {
    const op = c.op === "contains" ? words.contains : (words.ops?.[c.op] ?? OP_SYMBOLS[c.op] ?? c.op);
    return `${c.field ? labelOf(c.field) : words.missing} ${op} ${UNARY_OPS.includes(c.op) ? "" : valueText(c.value)}`.trim();
  };
  const walk = (grp: FilterGroup, nested: boolean): string => {
    const parts = grp.items.map((i) => (isGroup(i) ? walk(i, true) : cond(i))).filter(Boolean);
    const text = parts.join(` ${grp.op === "and" ? words.and : words.or} `);
    return nested && parts.length > 1 ? `(${text})` : text;
  };
  return walk(g, false);
}

const norm = (v: unknown) => (typeof v === "string" ? v.trim().toLowerCase() : v);
const text = (v: unknown) => String(v ?? "").toLowerCase();

/** Jeden warunek na wartości pola, te same reguły co `_match` po stronie serwera (`objects/records.py`). */
function holds(value: unknown, c: FilterCondition): boolean {
  if (c.op === "contains") {
    const needle = text(c.value);
    return Array.isArray(value) ? value.some((v) => text(v).includes(needle)) : text(value).includes(needle);
  }
  if (value === undefined || value === null) return c.op === "ne" && c.value !== null && c.value !== undefined;
  if (Array.isArray(value)) return c.op === "eq" ? value.includes(c.value) : c.op === "ne" ? !value.includes(c.value) : false;
  if (typeof value === "boolean" || c.op === "eq" || c.op === "ne") {
    const eq = norm(value) === norm(c.value) || text(value) === text(c.value);
    return c.op === "eq" ? eq : !eq;
  }
  const right = typeof value === "number" ? (String(c.value ?? "").trim() === "" ? NaN : Number(c.value)) : String(c.value ?? "");
  if (typeof right === "number" && Number.isNaN(right)) return false;
  const [a, b] = [value as number | string, right];
  return c.op === "gt" ? a > b : c.op === "gte" ? a >= b : c.op === "lt" ? a < b : c.op === "lte" ? a <= b : false;
}

/** Czy dane jednego rekordu spełniają filtr (pusta grupa: tak). */
export function matchesFilter(g: FilterGroup, data: Record<string, unknown>): boolean {
  if (!g.items.length) return true;
  const test = (i: FilterItem) => (isGroup(i) ? matchesFilter(i, data) : holds(data[i.field], i));
  return g.op === "and" ? g.items.every(test) : g.items.some(test);
}
