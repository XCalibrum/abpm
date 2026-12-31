// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Zgłoszenie listy czatowi na ekranie: co można na niej ustawić (szukanie, filtry, sortowanie, strona, zapisany
 * widok) i co na niej widać. Każda lista to zgłasza (pilnuje tego `view_assistant/tests/lists.test.tsx`). Parametry
 * zmieniają wyłącznie widok, nigdy dane.
 */
import { useRef } from "react";
import { pendingReads } from "./api";
import { useAssistantView, type ApplyResult } from "./assistantView";
import { joinValues, splitValues, VALUE_SEP } from "./filterValues";
import { useT } from "./i18n";

export interface Option {
  value: string;
  label: string;
}

export interface ListParam {
  key: string;
  label: string;
  value: string | number | boolean;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  set: (value: any) => void;
  /** wartość tylko z tej listy */
  options?: Option[];
  /** kilka wartości naraz (napis „a|b”, jak w `filterValues`) */
  multi?: boolean;
  type?: "text" | "number" | "flag" | "date";
  hint?: string;
  /** nazwa elementu z biblioteki → id (wybór z danych, które mogą urosnąć) */
  resolve?: (text: string) => Promise<string>;
}

export interface ListItem {
  id: string;
  name: string;
}

export interface AssistantList {
  params: (ListParam | false | null | undefined)[];
  total?: number;
  /** elementy bieżącej strony */
  items?: ListItem[];
  /** adres elementu z `{id}`, np. `/agents/{id}` */
  open?: string;
  /** treść ekranu widoczna dla człowieka (sekcje ustawień, komponenty strony) */
  outline?: () => string;
  /** false, dopóki lista się wczytuje */
  ready?: boolean;
  /** ponowny odczyt po zmianie elementów przez czat */
  refresh?: () => void;
}

const MAX_ITEMS = 50;
const MAX_OPTIONS = 150;
const MAX_STATE = 36_000;
/** tyle czekamy po zmianie, zanim sprawdzimy wczytanie (szukanie ma opóźnienie) */
const DEBOUNCE_MS = 400;
const LOAD_WAIT_MS = 4000;
/** widok zapisany stosuje się pierwszy (zmienia resztę), strona po filtrach (filtr wraca na pierwszą), zapis widoku na końcu */
const ORDER: Record<string, number> = { tab: -3, view: -2, folder: -1, page_size: 1, page: 2, save_view: 3 };

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));
const short = (text: string, max: number) => (text.length > max ? `${text.slice(0, max)}…` : text);

const typeOf = (p: ListParam) => (p.options ? "choice" : (p.type ?? (typeof p.value === "boolean" ? "flag" : typeof p.value === "number" ? "number" : "text")));

function describe(list: AssistantList): Record<string, unknown> {
  let limit = MAX_OPTIONS;
  for (;;) {
    const state = {
      params: list.params.filter((p): p is ListParam => !!p).map((p) => ({
        key: p.key,
        label: short(p.label, 80),
        type: typeOf(p),
        value: typeof p.value === "string" ? short(p.value, p.multi ? 2000 : 200) : p.value,
        ...(p.options ? { options: p.options.slice(0, limit).map((o) => ({ value: o.value, label: short(o.label, 80) })), more: p.options.length > limit } : {}),
        ...(p.hint ? { hint: short(p.hint, 1000) } : {}),
        ...(p.multi ? { multi: true } : {}),
      })),
      ...(list.total === undefined ? {} : { total: list.total }),
      items: (list.items ?? []).slice(0, MAX_ITEMS).map((i) => ({ id: i.id, name: short(i.name, 100) })),
      open: list.open ?? "",
    };
    if (limit <= 10 || JSON.stringify(state).length <= MAX_STATE) return state;
    limit = Math.floor(limit / 2);
  }
}

/** Kilka wartości od agenta: „a|b” albo „a, b”. */
const parted = (text: string) => (text.includes(VALUE_SEP) ? splitValues(text) : text.split(",").map((x) => x.trim()).filter(Boolean));

/** Wartość od agenta sprowadzona do tego, co przyjmuje kontrolka. `undefined` = niepoprawna. */
function coerce(p: ListParam, raw: unknown): string | number | boolean | undefined {
  const text = String(Array.isArray(raw) ? raw.join(VALUE_SEP) : (raw ?? ""));
  if (p.options) {
    const match = (one: string) => (p.options!.find((o) => o.value === one) ?? p.options!.find((o) => o.label.toLocaleLowerCase("pl") === one.toLocaleLowerCase("pl")))?.value;
    const whole = match(text);
    if (whole !== undefined || !p.multi) return whole;
    const parts = parted(text).map(match);
    return parts.length && parts.every((v) => v !== undefined) ? joinValues(parts.filter(Boolean) as string[]) : undefined;
  }
  const type = typeOf(p);
  if (type === "flag") return raw === true || text === "true" ? true : raw === false || text === "false" ? false : undefined;
  if (type === "number") return Number.isInteger(Number(text)) && Number(text) > 0 ? Number(text) : undefined;
  if (type === "date") return text === "" || /^\d{4}-\d{2}-\d{2}$/.test(text) ? text : undefined;
  return text.slice(0, p.multi ? 2000 : 200);
}

export function useAssistantList(list: AssistantList | null): void {
  const t = useT();
  const ref = useRef(list);
  ref.current = list;
  const find = (key: string) => ref.current?.params.find((p): p is ListParam => !!p && p.key === key);

  const apply = async (op: string, args: Record<string, unknown>): Promise<ApplyResult> => {
    const wanted = args.params as Record<string, unknown> | undefined;
    if (op !== "set" || !wanted) return { ok: false, message: t("view.cannot") };
    const changes: [string, string | number | boolean][] = [];
    // najpierw sprawdzamy wszystko: błąd w jednym nie zostawia listy przestawionej w połowie
    for (const [key, raw] of Object.entries(wanted).sort(([a], [b]) => (ORDER[a] ?? 0) - (ORDER[b] ?? 0))) {
      const param = find(key);
      if (!param) return { ok: false, message: t("view.param.unknown", { name: key }) };
      let value = coerce(param, raw);
      if (value === undefined) return { ok: false, message: t("view.param.bad", { name: param.label }) };
      if (param.resolve) {
        try {
          const resolve = param.resolve;
          value = param.multi ? joinValues(await Promise.all(parted(String(value)).map((one) => resolve(one)))) : await resolve(String(value));
        } catch (e) {
          return { ok: false, message: (e as Error).message };
        }
      }
      changes.push([key, value]);
    }
    for (const [key, value] of changes) {
      // świeża kontrolka po każdej zmianie: poprzednia mogła zmienić to, z czego ta liczy nowy stan
      const param = find(key);
      if (!param) return { ok: false, message: t("view.param.unknown", { name: key }) };
      param.set(value);
      await sleep(50);
    }
    await sleep(DEBOUNCE_MS);
    // po zmianie lista trzyma jeszcze poprzednią stronę: czekamy też, aż przyjdą odczyty z serwera
    for (let waited = 0; waited < LOAD_WAIT_MS && (ref.current?.ready === false || pendingReads() > 0); waited += 100) await sleep(100);
    await sleep(50);
    return { ok: true };
  };

  useAssistantView(list ? { kind: "list", state: describe(list), ready: list.ready, outline: list.outline, apply, refresh: () => ref.current?.refresh?.() } : null);
}

type T = ReturnType<typeof useT>;

export const searchParam = (t: T, value: string, set: (v: string) => void): ListParam => ({ key: "search", label: t("view.param.search"), value, set });

export const letterParam = (t: T, value: string, letters: [string, number][], set: (v: string) => void): ListParam => ({
  key: "letter",
  label: t("view.param.letter"),
  value,
  set,
  options: [{ value: "", label: t("list.alpha.all") }, ...letters.map(([l]) => ({ value: l, label: l }))],
});

export const pageParams = (t: T, page: number, setPage: (p: number) => void, size: number, setSize: (s: number) => void, sizes: readonly number[]): ListParam[] => [
  { key: "page", label: t("view.param.page"), value: page, type: "number", set: setPage },
  { key: "page_size", label: t("view.param.page_size"), value: String(size), set: (v: string) => setSize(Number(v)), options: sizes.map((s) => ({ value: String(s), label: String(s) })) },
];

/** Zapisane widoki listy: wybór istniejącego i zapis bieżących ustawień pod nazwą (ta sama nazwa nadpisuje). */
export function savedViewParams<V extends { id: string; name: string }>(t: T, views: V[], activeId: string, apply: (view: V | null) => void, save: (name: string, id?: string) => void): (ListParam | false)[] {
  return [
    views.length > 0 && {
      key: "view",
      label: t("list.view.label"),
      value: activeId,
      set: (id: string) => apply(views.find((v) => v.id === id) ?? null),
      options: [{ value: "", label: t("list.view.all") }, ...views.map((v) => ({ value: v.id, label: v.name }))],
    },
    {
      key: "save_view",
      label: t("list.view.save_as"),
      value: "",
      hint: t("view.param.save_view"),
      set: (name: string) => name.trim() && save(name.trim(), views.find((v) => v.name === name.trim())?.id),
    },
  ];
}
