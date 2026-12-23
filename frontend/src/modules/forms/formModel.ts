// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Model formularza zadania manualnego (zgodny z `forms.Form` z A20) i czyste operacje edytora.
 * Użytkownik wpisuje tylko etykiety — klucz pola powstaje z etykiety przy dodaniu i już się nie zmienia.
 */

import { pruneFilter, toFilterTree, type FilterGroup } from "@/modules/design_system/filterExpr";

export type FieldType = "text" | "textarea" | "number" | "date" | "boolean" | "choice" | "multi" | "spacer" | "info" | "image" | "table" | "status" | "amount" | "data" | "json" | "object" | "reference" | "file" | "record" | "user" | "group";
/** Pola wyniku tylko do odczytu: status (etykieta i kolor), kwota (waluta w `unit`), dane (pary klucz i wartość), JSON. */
export const RESULT_TYPES: FieldType[] = ["status", "amount", "data", "json"];

/** Skąd formularz podglądu bierze wartość pola: wpisuje człowiek / wynik wcześniejszego kroku / stała. */
export type FieldSource = "manual" | "step" | "const" | "system" | "input";
/** Którą część wyniku kroku bierze pole. */
export type SourcePart = "summary" | "link" | "file" | "error_message" | "error_step" | "process_name" | "run_link" | "started_at" | "table" | "field" | "data" | "tool_response";
/** Informacje o przebiegu dostępne jako źródło pola (`source = system`). */
export const SYSTEM_PARTS: SourcePart[] = ["error_message", "error_step", "process_name", "run_link", "started_at"];

export type Tone = "" | "success" | "danger" | "warning" | "info";
export interface FormOption {
  key: string;
  label: string;
  /** pole „status”: kolor etykiety */
  tone?: Tone;
}
export type DateFormat = "date" | "datetime" | "time";

export interface FormField {
  key: string;
  label: string;
  type: FieldType;
  required: boolean;
  help: string;
  /** opcje wyboru: `key` to wartość w wyniku (generowana z etykiety, stała), `label` tylko do wyświetlania */
  options: FormOption[];
  /** liczba: zakres, krok i jednostka */
  min?: number | null;
  max?: number | null;
  step_by?: number | null;
  unit?: string;
  /** data: format i zakres (w formacie pola) */
  date_format?: DateFormat;
  min_date?: string;
  max_date?: string;
  /** tekst i tekst wielolinijkowy: największa długość i wzorzec (wyrażenie regularne) */
  max_length?: number | null;
  pattern?: string;
  /** tylko blok podglądu i akceptacji */
  source?: FieldSource;
  step?: string;
  part?: SourcePart;
  ai?: boolean;
  /** `pick` = AI wybiera źródło z procesu, `generate` = AI tworzy dane według opisu */
  ai_mode?: "pick" | "generate";
  prompt?: string;
  value?: string;
  editable?: boolean;
  /** tabela: kolumny (klucz z etykiety) i tryb wyboru wierszy */
  columns?: TableColumn[];
  select?: "none" | "one" | "many";
  /** wygląd tabeli (domyślnie nagłówek i paski włączone, wiersze niezagęszczone) */
  show_header?: boolean;
  striped?: boolean;
  compact?: boolean;
  /** tabela ze stałą zawartością (źródło „stała”): wiersze wpisane w kreatorze, po jednym obiekcie na wiersz */
  rows?: Row[];
  /** element „Obiekt”: typ obiektu, rekordy z kroku odczytu albo według warunków, czy poprawki zapisują się w obiekcie */
  object_id?: string;
  records_from?: string;
  /** pole „record” wewnątrz nowego rekordu (odwołanie): tylko istniejący rekord */
  existing_only?: boolean;
  filters?: FilterGroup;
  save?: boolean;
  /** `part = field`: klucz pola z wcześniejszego zadania manualnego/podglądu */
  field?: string;
  /** `part = data` albo `tool_response`, a także `source = input`: ścieżka w danych (`a.b.0.c`) i operacja narzędzia */
  path?: string;
  operation?: string;
  /** tylko pola obiektu (kreator w trybie `record`): flagi, cel odwołania, ręczny ApiName i znacznik pola już zapisanego */
  unique?: boolean;
  filterable?: boolean;
  confidential?: boolean;
  ref_object?: string;
  api_key?: string;
  saved?: boolean;
  /** element „Grafika”: zdjęcie z biblioteki, kadr (ułamki oryginału) i szerokość w px (0 = pełna) */
  image_id?: string;
  crop?: { x: number; y: number; w: number; h: number } | null;
  width?: number;
}

export type Row = Record<string, string>;
/** Kolumna tabeli: etykieta oraz wygląd (wyrównanie, format wartości, szerokość względem innych). */
export interface TableColumn {
  key: string;
  label: string;
  align?: "left" | "center" | "right";
  format?: "text" | "number" | "date" | "link" | "badge";
  width?: "narrow" | "auto" | "wide";
}
/** Wartość pola „Tabela” w formularzu do wypełnienia: wiersze z danych zadania i numery zaznaczonych. */
export interface TableValue {
  rows: Row[];
  selected: number[];
}

export type Columns = 1 | 2 | 3 | 4;
export const MAX_COLUMNS = 4;

const H_TEXT: Record<HAlign, string> = { left: "text-left", center: "text-center", right: "text-right" };
const V_ITEMS: Record<VAlign, string> = { top: "items-start", middle: "items-center", bottom: "items-end" };
const H_SELF: Record<HAlign, string> = { left: "justify-self-start", center: "justify-self-center", right: "justify-self-end" };

/** Klasy siatki sekcji: wyrównanie tekstu poziomo i komórek w wierszu pionowo. */
export const alignClass = (sec: { halign?: HAlign; valign?: VAlign }): string => `${H_TEXT[sec.halign ?? "left"]} ${V_ITEMS[sec.valign ?? "top"]}`;
/** Elementy, które nie wypełniają komórki (przełącznik, tekst informacyjny, grafika), przesuwają się zgodnie z ułożeniem poziomym. */
export const selfAlignClass = (sec: { halign?: HAlign }): string => H_SELF[sec.halign ?? "left"];

/** Klasy siatki dla liczby kolumn sekcji (węższe ekrany zawsze mają mniej kolumn). */
export const GRID_CLASS: Record<Columns, string> = {
  1: "grid-cols-1",
  2: "sm:grid-cols-2",
  3: "sm:grid-cols-2 lg:grid-cols-3",
  4: "sm:grid-cols-2 lg:grid-cols-4",
};

export type HAlign = "left" | "center" | "right";
export type VAlign = "top" | "middle" | "bottom";

export interface FormSection {
  title: string;
  /** liczba kolumn sekcji (domyślnie jedna) */
  columns?: Columns;
  /** ułożenie elementów w komórkach: poziomo i pionowo (domyślnie lewo i góra) */
  halign?: HAlign;
  valign?: VAlign;
  fields: FormField[];
}

export interface Form {
  /** tryb tylko do odczytu: człowiek tylko akceptuje albo odrzuca */
  read_only?: boolean;
  sections: FormSection[];
}

export const FIELD_GROUPS: { id: string; types: FieldType[] }[] = [
  { id: "basic", types: ["text", "textarea", "number", "date", "boolean"] },
  { id: "choice", types: ["choice", "multi"] },
  { id: "layout", types: ["spacer", "info", "image"] },
  { id: "data", types: ["table", "object", "record", "file", "user", "group"] },
  { id: "result", types: ["status", "amount", "data", "json"] },
];
/** Opcje z kluczami: pusty klucz powstaje z etykiety (unikalny w polu) — tak samo jak zrobi to serwer przy zapisie. */
export function resolveOptions(options: FormOption[]): FormOption[] {
  const used = new Set(options.map((o) => o.key).filter(Boolean));
  return options.map((o) => {
    if (o.key) return o;
    const base = slugify(o.label, "opcja");
    let key = base;
    for (let n = 2; used.has(key); n += 1) key = `${base}_${n}`;
    used.add(key);
    return { ...o, key };
  });
}
export const optionLabel = (field: FormField, key: unknown): string => field.options.find((o) => o.key === key)?.label ?? String(key ?? "");

export const OPTION_TYPES: FieldType[] = ["choice", "multi"];
/** Status ma opcje (wartość na etykietę i kolor), ale nie wymaga ich. */
export const OPTIONAL_OPTION_TYPES: FieldType[] = ["status"];
/** Pola bez własnej wartości: pusta linia, tekst informacyjny (Markdown w `value`) i obiekt (rekordy obsługuje silnik). */
export const DISPLAY_TYPES: FieldType[] = ["spacer", "info", "object", "image"];
export const isInput = (f: FormField) => !DISPLAY_TYPES.includes(f.type);
export const MAX_FIELDS = 100;
export const MAX_SECTIONS = 20;

export const emptyForm = (): Form => ({ sections: [{ title: "", fields: [] }] });
export const formOf = (form: Form | undefined): Form => (form && form.sections.length > 0 ? form : emptyForm());
export const fieldCount = (form: Form) => form.sections.reduce((n, s) => n + s.fields.length, 0);
export const allFields = (form: Form) => form.sections.flatMap((s) => s.fields);
/** Liczba pól z wartością (bez pustych linii i tekstów). */
export const inputCount = (form: Form) => allFields(form).filter((f) => isInput(f) || f.type === "object").length;

const POLISH: Record<string, string> = { ą: "a", ć: "c", ę: "e", ł: "l", ń: "n", ó: "o", ś: "s", ź: "z", ż: "z" };

/** Klucz z etykiety (jak `forms.slugify` w A20): małe litery bez ogonków, `_`, zaczyna się od litery. */
export function slugify(label: string, fallback = "pole"): string {
  const s = label
    .toLowerCase()
    .replace(/[ąćęłńóśźż]/g, (c) => POLISH[c] ?? c)
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "")
    .slice(0, 40);
  return !s || !/^[a-z]/.test(s) ? `${fallback}_${s}`.replace(/_+$/, "") : s;
}

export function uniqueKey(form: Form, label: string): string {
  const used = new Set(allFields(form).map((f) => f.key));
  const base = slugify(label);
  let key = base;
  for (let n = 2; used.has(key); n += 1) key = `${base}_${n}`;
  return key;
}

export interface Pos {
  s: number;
  f: number;
}

const replaceAt = <T,>(list: T[], i: number, item: T) => list.map((x, j) => (j === i ? item : x));

export function newField(form: Form, type: FieldType, label: string, columnLabel = "Kolumna 1"): FormField {
  const display = DISPLAY_TYPES.includes(type);
  const own = type === "spacer" || type === "image" ? "" : label;
  const field: FormField = { key: uniqueKey(form, own || (type === "image" ? "grafika" : "linia")), label: own, type, required: type !== "boolean" && !display && !RESULT_TYPES.includes(type), help: "", options: OPTION_TYPES.includes(type) ? [{ key: "", label: "" }, { key: "", label: "" }] : [], ...(type === "info" ? { value: "" } : {}), ...(type === "image" ? { image_id: "", crop: null, width: 0 } : {}), ...(type === "object" ? { object_id: "", records_from: "", editable: true, save: true } : {}), ...(type === "record" ? { object_id: "" } : {}), ...(type === "table" ? { columns: [{ key: slugify(columnLabel, "kolumna"), label: columnLabel }], select: "one" as const, source: "step" as const, part: "table" as const } : {}) };
  // formularz tylko do odczytu: człowiek niczego nie wpisze, więc nowe pole od razu bierze wartość z kroku procesu
  if (form.read_only && !display && !field.source) return { ...field, source: "step", part: "summary", required: false, editable: false };
  return field;
}

/** Pole w formularzu tylko do odczytu bez źródła danych (wpisywane przez człowieka, który niczego nie wpisze). */
export const lacksSource = (form: Form, f: FormField): boolean => !!form.read_only && isInput(f) && (f.source ?? "manual") === "manual" && !f.ai;

/** Wstawia pole w sekcji `s` na pozycji `index` (po ostatnim, gdy brak). */
export function insertField(form: Form, s: number, index: number, field: FormField): Form {
  const section = form.sections[s];
  if (!section || fieldCount(form) >= MAX_FIELDS) return form;
  const fields = [...section.fields];
  fields.splice(Math.max(0, Math.min(index, fields.length)), 0, field);
  return { ...form, sections: replaceAt(form.sections, s, { ...section, fields }) };
}

/** Przenosi pole na miejsce `to` (pozycja liczona przed wyjęciem pola — jak wskazuje linia upuszczenia). */
export function moveField(form: Form, from: Pos, to: Pos): Form {
  const field = form.sections[from.s]?.fields[from.f];
  if (!field || !form.sections[to.s]) return form;
  const sections = form.sections.map((sec) => ({ ...sec, fields: [...sec.fields] }));
  let index = to.f;
  if (from.s === to.s && from.f < to.f) index -= 1;
  (sections[from.s] as FormSection).fields.splice(from.f, 1);
  const target = (sections[to.s] as FormSection).fields;
  target.splice(Math.max(0, Math.min(index, target.length)), 0, field);
  return { ...form, sections };
}

export function updateField(form: Form, pos: Pos, patch: Partial<FormField>): Form {
  const section = form.sections[pos.s];
  const field = section?.fields[pos.f];
  if (!section || !field) return form;
  const next = { ...field, ...patch };
  if (patch.type) {
    next.options = OPTION_TYPES.includes(patch.type) ? (field.options.length ? field.options : [{ key: "", label: "" }, { key: "", label: "" }]) : [];
  }
  return { ...form, sections: replaceAt(form.sections, pos.s, { ...section, fields: replaceAt(section.fields, pos.f, next) }) };
}

export function removeField(form: Form, pos: Pos): Form {
  const section = form.sections[pos.s];
  if (!section) return form;
  return { ...form, sections: replaceAt(form.sections, pos.s, { ...section, fields: section.fields.filter((_, i) => i !== pos.f) }) };
}

export function duplicateField(form: Form, pos: Pos, copyLabel: string): Form {
  const field = form.sections[pos.s]?.fields[pos.f];
  if (!field) return form;
  const label = `${field.label} ${copyLabel}`.trim();
  return insertField(form, pos.s, pos.f + 1, { ...field, label, key: uniqueKey(form, label), saved: undefined, api_key: undefined, options: field.options.map((o) => ({ ...o, key: "" })) });
}

export const addSection = (form: Form): Form => insertSection(form, form.sections.length);
/** Nowa, pusta sekcja na miejscu `at` (0 = na początku). */
export function insertSection(form: Form, at: number): Form {
  if (form.sections.length >= MAX_SECTIONS) return form;
  const sections = [...form.sections];
  sections.splice(Math.max(0, Math.min(at, sections.length)), 0, { title: "", columns: 1, fields: [] });
  return { ...form, sections };
}
/** Przeniesienie sekcji `from` przed miejsce `to` (indeksy jak przed przeniesieniem). */
export function moveSection(form: Form, from: number, to: number): Form {
  const section = form.sections[from];
  if (!section) return form;
  const index = from < to ? to - 1 : to;
  if (index === from) return form;
  const sections = form.sections.filter((_, i) => i !== from);
  sections.splice(Math.max(0, Math.min(index, sections.length)), 0, section);
  return { ...form, sections };
}
export const updateSection = (form: Form, s: number, patch: Partial<Pick<FormSection, "title" | "columns" | "halign" | "valign">>): Form => ({ ...form, sections: form.sections.map((sec, i) => (i === s ? { ...sec, ...patch } : sec)) });
export function removeSection(form: Form, s: number): Form {
  const sections = form.sections.filter((_, i) => i !== s);
  return { ...form, sections: sections.length > 0 ? sections : [{ title: "", fields: [] }] };
}

export type ProblemCode = "label" | "options" | "duplicate_options" | "columns" | "no_source" | "ref";
export interface Problem {
  pos: Pos;
  code: ProblemCode;
}

/** Co blokuje zapis formularza: puste etykiety, wybór bez opcji, powtórzone opcje. */
export function problems(form: Form): Problem[] {
  const out: Problem[] = [];
  form.sections.forEach((sec, s) =>
    sec.fields.forEach((field, f) => {
      const pos = { s, f };
      if (!field.label.trim() && field.type !== "spacer" && field.type !== "image") out.push({ pos, code: "label" });
      if (field.type === "table" && field.source !== "step" && !(field.columns ?? []).some((c) => c.label.trim())) out.push({ pos, code: "columns" });
      if ((field.type === "reference" && !field.ref_object) || (field.type === "record" && !field.object_id)) out.push({ pos, code: "ref" });
      if (lacksSource(form, field)) out.push({ pos, code: "no_source" });
      if (OPTION_TYPES.includes(field.type)) {
        const opts = resolveOptions(field.options.filter((o) => o.label.trim()).map((o) => ({ ...o, label: o.label.trim() })));
        if (opts.length === 0) out.push({ pos, code: "options" });
        else if (new Set(opts.map((o) => o.key)).size !== opts.length || new Set(opts.map((o) => o.label)).size !== opts.length) out.push({ pos, code: "duplicate_options" });
      }
    }),
  );
  return out;
}

/**
 * Wersja do zapisu: obcięte etykiety i opcje bez pustych. Klucze pól dodanych w tej sesji (nieobecne w `savedKeys`)
 * dostają nazwę z ostatecznej etykiety; klucze już zapisane zostają bez zmian.
 */
export function cleanForm(form: Form, savedKeys: ReadonlySet<string> = new Set(allFields(form).map((f) => f.key))): Form {
  const taken = new Set(allFields(form).filter((f) => savedKeys.has(f.key)).map((f) => f.key));
  return {
    ...form,
    sections: form.sections.map((sec) => ({
      ...sec,
      title: sec.title.trim(),
      fields: sec.fields.map((f) => {
        let key = f.key;
        if (!savedKeys.has(key)) {
          const base = slugify(f.label);
          key = base;
          for (let n = 2; taken.has(key); n += 1) key = `${base}_${n}`;
          taken.add(key);
        }
        const cols = (f.columns ?? []).filter((c) => c.label.trim());
        const used = new Set<string>();
        const columns = cols.map((c) => {
          let base = c.key || slugify(c.label, "kolumna");
          for (let n = 2; used.has(base); n += 1) base = `${c.key || slugify(c.label, "kolumna")}_${n}`;
          used.add(base);
          return { ...c, key: base, label: c.label.trim() };
        });
        return { ...f, ...(f.type === "table" ? { columns } : {}), ...(f.type === "object" ? { filters: pruneFilter(toFilterTree(f.filters)) } : {}), key, label: f.label.trim(), help: f.help.trim(), options: OPTION_TYPES.includes(f.type) ? resolveOptions(f.options.filter((o) => o.label.trim()).map((o) => ({ ...o, label: o.label.trim() }))) : [] };
      }),
    })),
  };
}

export type Values = Record<string, unknown>;

/** Wartości początkowe: tak/nie = nie, reszta pusta. */
export function initialValues(form: Form): Values {
  const out: Values = {};
  for (const f of allFields(form).filter(isInput)) out[f.key] = f.type === "boolean" ? false : f.type === "multi" ? [] : f.type === "table" ? ({ rows: f.source === "const" ? (f.rows ?? []) : [], selected: [] } satisfies TableValue) : "";
  return out;
}

/** Wartości początkowe z danych zadania (`prefill`): tabele dostają wiersze z serwera, reszta — wartość pola. */
export function withPrefill(form: Form, prefill: Record<string, unknown> | null | undefined): Values {
  const out = initialValues(form);
  for (const f of allFields(form).filter(isInput)) {
    const given = prefill?.[f.key];
    if (f.type === "table") out[f.key] = { rows: Array.isArray(given) ? (given as Row[]) : [], selected: [] } satisfies TableValue;
    else if (given !== undefined) out[f.key] = given;
  }
  // tekst informacyjny wygenerowany przez AI: treść przychodzi w danych zadania
  for (const f of allFields(form).filter((x) => x.type === "info" && x.ai)) if (typeof prefill?.[f.key] === "string") out[f.key] = prefill[f.key];
  return out;
}

/** Wartości do wysłania: tabela → tylko numery zaznaczonych wierszy (wiersze serwer bierze z danych zadania). */
export function toPayload(form: Form, values: Values): Values {
  const out: Values = { ...values };
  for (const f of allFields(form).filter((x) => x.type === "table")) out[f.key] = (values[f.key] as TableValue | undefined)?.selected ?? [];
  return out;
}


/** Tryb tylko do odczytu: człowiek niczego nie zmienia, więc żadne pole nie może być „do zmiany” ani wymagane. */
export function setReadOnly(form: Form, readOnly: boolean): Form {
  if (!readOnly) return { ...form, read_only: false };
  return {
    ...form,
    read_only: true,
    sections: form.sections.map((s) => ({ ...s, fields: s.fields.map((f) => (isInput(f) ? { ...f, editable: false, required: false } : f)) })),
  };
}
