// SPDX-License-Identifier: LicenseRef-ABPM
import { AI_FIELD_TYPES, AiFieldAssistant } from "./AiFieldAssistant";
import { AlignCenter, AlignCenterHorizontal, AlignCenterVertical, AlignEndHorizontal, AlignEndVertical, AlignLeft, AlignRight, AlignStartHorizontal, AlignStartVertical, ArrowDown, ArrowUp, Braces, Calendar, Coins, FileJson, ChevronsLeftRight, ChevronsRightLeft, Copy, Database, GripVertical, Paperclip, Hash, Image as ImageIcon, Info, LayoutList, Link2, ListChecks, ListTodo, ListTree, Lock, LockOpen, Minus, MoveHorizontal, Pencil, Waypoints, FileBox, Plus, Space, Table2, Tag, ToggleLeft, Trash2, Type, User, Users, X, type LucideIcon } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Button, Card, ConfirmDialog, InfoTip, ImageSetupField, InputField, Modal, RichTextField, Segmented, Switch, TextArea } from "@/modules/design_system";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import { FieldSourceEditor } from "./FieldSourceEditor";
import { fieldRef, FormScopeProvider, sectionRef, useFormScope } from "./formTranslations";
import { FormFill } from "./FormFill";
import { FormPickPreview } from "./FormPickPreview";
import { ObjectChoice } from "./RecordPicker";
import {
  FIELD_GROUPS,
  isInput,
  OPTION_TYPES,
  duplicateField,
  initialValues,
  insertField,
  insertSection,
  moveField,
  moveSection,
  newField,
  problems,
  removeField,
  removeSection,
  updateField,
  updateSection,
  alignClass,
  GRID_CLASS,
  type HAlign,
  type VAlign,
  MAX_COLUMNS,
  resolveOptions,
  slugify,
  type DateFormat,
  type FormOption,
  type Tone,
  type Columns,
  type FieldType,
  type Form,
  type FormField,
  type Pos,
  type Row,
  type TableColumn,
  type Values,
} from "./formModel";

export type { SourceStep } from "./FieldSourceEditor";
import type { FieldSourcePicker, SourceStep } from "./FieldSourceEditor";
import { savedLocally } from "@/shared/saveStatus";

export const TYPE_ICONS: Record<FieldType, LucideIcon> = {
  text: Type,
  textarea: AlignLeft,
  number: Hash,
  date: Calendar,
  boolean: ToggleLeft,
  choice: ListTodo,
  multi: ListChecks,
  table: Table2,
  spacer: Space,
  info: Info,
  image: ImageIcon,
  status: Tag,
  amount: Coins,
  data: Braces,
  json: FileJson,
  object: Database,
  reference: Waypoints,
  file: Paperclip,
  record: FileBox,
  user: User,
  group: Users,
};

/** Paleta pól obiektu: tylko to, co obiekt przechowuje. */
const RECORD_GROUPS: { id: string; types: FieldType[] }[] = [
  { id: "basic", types: ["text", "textarea", "number", "date", "boolean"] },
  { id: "choice", types: ["choice", "multi"] },
  { id: "layout", types: ["image"] },
  { id: "data", types: ["reference", "file"] },
];

/** Kreator w trybie pól obiektu: własne ustawienia pola, podgląd formularza rekordu i błędy z serwera. */
export interface RecordMode {
  settings: (field: FormField, patch: (p: Partial<FormField>) => void) => ReactNode;
  preview: () => ReactNode;
  error?: (field: FormField) => string | undefined;
  /** dopisek w wierszu pola (flagi, ApiName) */
  detail?: (field: FormField) => ReactNode;
  /** pokazuj klucze opcji (tylko do odczytu) */
  showKeys?: boolean;
  /** listy powiązane: element palety „Dane” i bloczki pod sekcjami (`disabledHint` = dlaczego jeszcze nie można dodać) */
  related?: { onAdd: () => void; disabledHint?: string; blocks: ReactNode };
}

/** Kreator w trybie układu rekordu: rozkłada gotowe pola obiektu w sekcjach, bez zmiany ich definicji. */
export interface LayoutMode {
  /** wszystkie pola, które można położyć w układzie; w palecie są te, których jeszcze nie ma na płótnie */
  fields: FormField[];
  preview: () => ReactNode;
  /** ustawienia pola w układzie (np. własna etykieta): wtedy pole ma ołówek */
  settings?: (field: FormField, patch: (p: Partial<FormField>) => void) => ReactNode;
  /** tylko sekcje, kolumny i pola: bez grafiki i wyrównania (układ, który rysuje ktoś inny, np. dodatek) */
  plain?: boolean;
}

/** od tylu wolnych pól paleta układu dostaje szukanie */
const SEARCH_FROM = 9;

const NO_KEYS: ReadonlySet<string> = new Set();
const DATE_INPUT = { date: "date", datetime: "datetime-local", time: "time" } as const;
const ICON_BTN = "grid h-7 w-7 place-items-center rounded-md text-muted hover:bg-raised hover:text-text";

type Sel = { kind: "field"; pos: Pos } | { kind: "section"; s: number } | null;
type Drag = { kind: "new"; type: FieldType } | { kind: "existing"; key: string } | { kind: "move"; from: Pos } | { kind: "new-section" } | { kind: "section"; from: number } | { kind: "related" } | null;
type FieldDrag = Extract<Drag, { kind: "new" | "existing" | "move" }>;
const isFieldDrag = (d: Drag): d is FieldDrag => d?.kind === "new" || d?.kind === "existing" || d?.kind === "move";
const isSectionDrag = (d: Drag) => d?.kind === "new-section" || d?.kind === "section";

/** „Zaawansowany” (przełącznik w oknie pola): wyłączony = użytkownik opisuje element słowami i wpisuje etykiety, włączony = ustawienia ręczne (klucze opcji, zakresy, formaty). */
const ADVANCED_KEY = "abpm.forms.advanced";
/** dawny przełącznik „Techniczny” w nagłówku kreatora */
const LEGACY_TECH_KEY = "abpm.forms.technical";
const readAdvanced = () => {
  try {
    const v = localStorage.getItem(ADVANCED_KEY);
    return v === null ? localStorage.getItem(LEGACY_TECH_KEY) === "1" : v === "1";
  } catch {
    return false;
  }
};
const saveAdvanced = (on: boolean) => {
  try {
    localStorage.setItem(ADVANCED_KEY, on ? "1" : "0");
    savedLocally();
  } catch {
    /* preferencja tylko na tę sesję */
  }
};

/** Linia upuszczenia między polami (rozszerza się, gdy ktoś coś przeciąga). */
function DropZone({ active, onDrop, label, tall }: { active: boolean; onDrop: () => void; label?: string; tall?: boolean }) {
  const [over, setOver] = useState(false);
  return (
    <div
      data-dropzone
      onDragOver={(e) => {
        if (!active) return;
        e.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => {
        e.preventDefault();
        setOver(false);
        onDrop();
      }}
      className={cn("grid place-items-center rounded-md border border-dashed text-xs transition-all", active ? (tall ? "min-h-14" : "h-6") : tall ? "min-h-14" : "h-1.5", over ? "border-solid border-accent bg-accent/15 text-accent ring-2 ring-accent/30" : active ? "border-accent/50 bg-accent/5 text-accent/80" : tall ? "border-border text-muted" : "border-transparent")}
    >
      {(tall || over) && label}
    </div>
  );
}

/** Miejsce pola o kluczu `key` w formularzu. */
function findPos(form: Form, key: string): Pos | null {
  for (let s = 0; s < form.sections.length; s += 1) {
    const f = form.sections[s]!.fields.findIndex((x) => x.key === key);
    if (f >= 0) return { s, f };
  }
  return null;
}

/** Klucz opcji ze sluga etykiety, unikalny wśród pozostałych opcji pola. */
function optionKey(label: string, others: string[]): string {
  const base = slugify(label, "opcja");
  let key = base;
  for (let n = 2; others.includes(key); n += 1) key = `${base}_${n}`;
  return key;
}

/**
 * Lista opcji wyboru: dodawanie, usuwanie i kolejność przeciąganiem. Klucz (wartość w danych) powstaje ze sluga etykiety
 * i idzie za nią, dopóki opcja nie jest zapisana (`saved`). Zapisany klucz zostaje, żeby przebiegi nie zgubiły danych.
 * W widoku zaawansowanym klucz można wpisać ręcznie (kontrola unikalności, ostrzeżenie przy zapisanej opcji).
 */
function OptionsEditor({ options, onChange, advanced, saved, showKeys, fieldKey }: { fieldKey?: string; options: FormOption[]; onChange: (o: FormOption[]) => void; advanced: boolean; saved: ReadonlySet<string>; showKeys?: boolean }) {
  const t = useT();
  const scope = useFormScope();
  const [dragging, setDragging] = useState<number | null>(null);
  const resolved = resolveOptions(options.map((o) => (o.label.trim() || o.key ? o : { ...o, key: "" })));
  const keyOf = (o: FormOption, i: number) => (o.label.trim() || o.key ? (resolved[i]?.key ?? "") : "");
  const lost = [...saved].filter((k) => k && options.every((o) => o.key !== k));
  const setLabel = (i: number, label: string) =>
    onChange(
      options.map((x, j) => {
        if (j !== i) return x;
        const others = options.filter((_, k) => k !== i).map((o) => o.key).filter(Boolean);
        // klucz idzie za etykietą, dopóki opcja nie jest zapisana i nikt go nie wpisał ręcznie
        const auto = !saved.has(x.key) && (!x.key || x.key === optionKey(x.label, others));
        return { ...x, label, ...(auto ? { key: label.trim() ? optionKey(label, others) : "" } : {}) };
      }),
    );
  const drop = (to: number) => {
    if (dragging === null || dragging === to) return setDragging(null);
    const list = [...options];
    const [moved] = list.splice(dragging, 1);
    list.splice(to, 0, moved as FormOption);
    setDragging(null);
    onChange(list);
  };
  return (
    <fieldset className="space-y-2">
      <legend className="mb-1 text-sm text-muted">{t("form.field.options")}</legend>
      <ul className="space-y-1.5">
        {options.map((o, i) => {
          const key = keyOf(o, i);
          const duplicate = !!key && options.some((x, j) => j < i && keyOf(x, j) === key);
          return (
            <li
              key={i}
              data-option={i}
              onDragOver={(e) => {
                if (dragging === null) return;
                e.preventDefault();
              }}
              onDrop={(e) => {
                e.preventDefault();
                drop(i);
              }}
              className={cn("space-y-1 rounded-md", dragging === i && "opacity-40")}
            >
              <div className="flex items-end gap-1.5">
                <span
                  draggable
                  role="button"
                  tabIndex={-1}
                  aria-label={t("form.field.move_option", { n: i + 1 })}
                  onDragStart={() => setDragging(i)}
                  onDragEnd={() => setDragging(null)}
                  className="mb-2 shrink-0 cursor-grab text-muted active:cursor-grabbing"
                >
                  <GripVertical size={14} aria-hidden />
                </span>
                <InputField className="flex-1" label={t("form.field.option", { n: i + 1 })} value={o.label} translateRef={scope && fieldKey && keyOf(o, i) ? fieldRef(scope, fieldKey, `o:${keyOf(o, i)}`) : undefined} onChange={(label) => setLabel(i, label)} />
                {advanced && (
                  <InputField
                    className="w-40 shrink-0"
                    label={t("form.field.option_key_of", { n: i + 1 })}
                    value={o.key}
                    placeholder={key}
                    onChange={(k) => onChange(options.map((x, j) => (j === i ? { ...x, key: k.trim() } : x)))}
                    error={duplicate ? t("form.field.option_key_taken") : undefined}
                  />
                )}
                {showKeys && (
                  <span className="mb-2 w-40 shrink-0 truncate font-mono text-xs text-muted" title={key} aria-label={t("form.field.option_key_of", { n: i + 1 })}>
                    {key}
                  </span>
                )}
                <Button variant="ghost" aria-label={t("form.field.remove_option", { n: i + 1 })} onClick={() => onChange(options.filter((_, j) => j !== i))}>
                  <X size={14} aria-hidden />
                </Button>
              </div>
            </li>
          );
        })}
      </ul>
      {lost.length > 0 && (
        <p role="status" className="text-xs text-warning">
          {t("form.field.option_key_lost", { keys: lost.join(", ") })}
        </p>
      )}
      <Button onClick={() => onChange([...options, { key: "", label: "" }])}>
        <Plus size={14} aria-hidden />
        {t("form.field.add_option")}
      </Button>
    </fieldset>
  );
}

const TONES: Tone[] = ["", "success", "danger", "warning", "info"];

/** Status: wartość z danych (np. 20) na etykietę i kolor. Wartości spoza listy zostają pokazane bez koloru. */
function StatusOptionsEditor({ options, onChange }: { options: FormOption[]; onChange: (o: FormOption[]) => void }) {
  const t = useT();
  const set = (i: number, patch: Partial<FormOption>) => onChange(options.map((x, j) => (j === i ? { ...x, ...patch } : x)));
  return (
    <fieldset className="space-y-2">
      <legend className="mb-1 text-sm text-muted">{t("form.status.options")}</legend>
      {options.map((o, i) => (
        <div key={i} className="grid grid-cols-[6rem_1fr_auto] items-end gap-1.5">
          <InputField label={t("form.status.value")} value={o.key} onChange={(key) => set(i, { key })} />
          <InputField label={t("form.status.label")} value={o.label} onChange={(label) => set(i, { label })} />
          <Button variant="ghost" aria-label={t("form.field.remove_option", { n: i + 1 })} onClick={() => onChange(options.filter((_, j) => j !== i))}>
            <X size={14} aria-hidden />
          </Button>
          <div className="col-span-3">
            <Segmented label={t("form.status.tone")} value={o.tone ?? ""} onChange={(tone) => set(i, { tone })} options={TONES.map((x) => ({ value: x, label: t(`form.status.tone.${x || "none"}`) }))} />
          </div>
        </div>
      ))}
      <Button onClick={() => onChange([...options, { key: "", label: "", tone: "" }])}>
        <Plus size={14} aria-hidden />
        {t("form.field.add_option")}
      </Button>
    </fieldset>
  );
}

/** Blok ustawień z nagłówkiem: każda grupa opcji tabeli jest osobnym, podpisanym polem. */
function SettingsBlock({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section aria-label={title} className="space-y-2.5 rounded-lg border border-border bg-surface p-3">
      <h4 className="text-[11px] font-semibold uppercase tracking-wide text-muted">{title}</h4>
      {children}
    </section>
  );
}

/** Podpisany wybór jednej opcji (mała etykieta nad przełącznikiem). */
function Labeled({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="space-y-1">
      <p className="text-xs text-muted">{label}</p>
      {children}
    </div>
  );
}

const FORMAT_ICONS = [["text", Type], ["number", Hash], ["date", Calendar], ["link", Link2], ["badge", Tag]] as const;
const WIDTH_ICONS = [["narrow", ChevronsRightLeft], ["auto", MoveHorizontal], ["wide", ChevronsLeftRight]] as const;

/** Nowa kolumna z kluczem nadanym od razu (unikalnym w tabeli): klucz zostaje przy zmianie etykiety. */
function newColumn(existing: TableColumn[], label: string): TableColumn {
  const used = new Set(existing.map((c) => c.key));
  let n = existing.length + 1;
  while (used.has(`kolumna_${n}`)) n += 1;
  return { key: `kolumna_${n}`, label };
}

/** Stała tabela: każdy wiersz to jedna krotka wartości kolumn, wpisywana wprost (bez źródła z procesu). */
function RowsEditor({ field, onChange }: { field: FormField; onChange: (patch: Partial<FormField>) => void }) {
  const t = useT();
  const columns = (field.columns ?? []).filter((c) => c.key);
  const rows = field.rows ?? [];
  const setRows = (next: Row[]) => onChange({ rows: next });
  if (columns.length === 0) return <p className="text-xs text-muted">{t("form.rows.no_columns")}</p>;
  const grid = { gridTemplateColumns: `repeat(${columns.length}, minmax(0, 1fr)) 2rem` };
  return (
    <div className="space-y-2">
      {rows.length > 0 && (
        <div aria-hidden className="grid gap-2 px-0.5 text-[11px] font-semibold uppercase tracking-wide text-muted" style={grid}>
          {columns.map((c) => (
            <span key={c.key} className="truncate">
              {c.label}
            </span>
          ))}
          <span />
        </div>
      )}
      <ul className="space-y-1.5">
        {rows.map((row, i) => (
          <li key={i} className="grid items-center gap-2" style={grid}>
            {columns.map((c) => (
              <input
                key={c.key}
                aria-label={`${t("form.rows.cell", { n: i + 1 })}: ${c.label}`}
                value={row[c.key] ?? ""}
                onChange={(e) => setRows(rows.map((r, j) => (j === i ? { ...r, [c.key]: e.target.value } : r)))}
                className="w-full min-w-0 rounded-md border border-field bg-surface px-2 py-1 text-sm"
              />
            ))}
            <Button variant="ghost" className="h-7 w-7 p-0" aria-label={t("form.rows.remove", { n: i + 1 })} onClick={() => setRows(rows.filter((_, j) => j !== i))}>
              <X size={14} aria-hidden />
            </Button>
          </li>
        ))}
      </ul>
      <button type="button" onClick={() => setRows([...rows, Object.fromEntries(columns.map((c) => [c.key, ""]))])} className="flex w-full items-center justify-center gap-1.5 rounded-lg border border-dashed border-border px-3 py-2 text-sm text-muted hover:border-accent hover:text-accent">
        <Plus size={14} aria-hidden />
        {t("form.rows.add")}
      </button>
    </div>
  );
}

/** Kolumny tabeli i jej wygląd: kolumny (nazwa, wyrównanie, format, szerokość, kolejność), wygląd, wybór wierszy. */
function TableSettings({ field, onChange, plain }: { field: FormField; onChange: (patch: Partial<FormField>) => void; plain?: boolean }) {
  const t = useT();
  const scope = useFormScope();
  const set = (next: TableColumn[]) => onChange({ columns: next });
  const patchColumn = (i: number, patch: Partial<TableColumn>) => set((field.columns ?? []).map((x, j) => (j === i ? { ...x, ...patch } : x)));
  const move = (i: number, by: -1 | 1) => {
    const list = [...(field.columns ?? [])];
    const to = i + by;
    if (to < 0 || to >= list.length) return;
    [list[i], list[to]] = [list[to] as TableColumn, list[i] as TableColumn];
    set(list);
  };
  const mode = field.select ?? "one";
  return (
    <div className="space-y-3">
      <SettingsBlock title={t("form.table.columns")}>
        <ul className="space-y-2">
          {(field.columns ?? []).map((c, i, all) => (
            <li key={i} className="space-y-2 rounded-lg border border-border bg-raised/40 p-2.5">
              <div className="flex items-end gap-1.5">
                <InputField className="flex-1" label={t("form.column.label", { n: i + 1 })} value={c.label} translateRef={scope && c.key ? fieldRef(scope, field.key, `c:${c.key}`) : undefined} onChange={(label) => patchColumn(i, { label })} />
                <Button variant="ghost" aria-label={t("form.column.up", { n: i + 1 })} disabled={i === 0} onClick={() => move(i, -1)}>
                  <ArrowUp size={14} aria-hidden />
                </Button>
                <Button variant="ghost" aria-label={t("form.column.down", { n: i + 1 })} disabled={i === all.length - 1} onClick={() => move(i, 1)}>
                  <ArrowDown size={14} aria-hidden />
                </Button>
                <Button variant="ghost" aria-label={t("form.column.remove", { n: i + 1 })} onClick={() => set(all.filter((_, j) => j !== i))}>
                  <X size={14} aria-hidden />
                </Button>
              </div>
              {!plain && <div className="flex flex-wrap gap-x-4 gap-y-2">
                <Labeled label={t("form.column.format")}>
                  <Segmented
                    label={t("form.column.format_of", { n: i + 1 })}
                    value={c.format ?? "text"}
                    onChange={(format) => patchColumn(i, { format, ...(format === "number" && (c.align ?? "left") === "left" ? { align: "right" as const } : {}) })}
                    iconOnly
                    options={FORMAT_ICONS.map(([v, icon]) => ({ value: v, label: t(`form.column.format.${v}`), icon }))}
                  />
                </Labeled>
                <Labeled label={t("form.column.align")}>
                  <Segmented
                    label={t("form.column.align_of", { n: i + 1 })}
                    value={c.align ?? "left"}
                    onChange={(align) => patchColumn(i, { align })}
                    iconOnly
                    options={[
                      { value: "left", label: t("form.column.align.left"), icon: AlignLeft },
                      { value: "center", label: t("form.column.align.center"), icon: AlignCenter },
                      { value: "right", label: t("form.column.align.right"), icon: AlignRight },
                    ]}
                  />
                </Labeled>
                <Labeled label={t("form.column.width")}>
                  <Segmented
                    label={t("form.column.width_of", { n: i + 1 })}
                    value={c.width ?? "auto"}
                    onChange={(width) => patchColumn(i, { width })}
                    iconOnly
                    options={WIDTH_ICONS.map(([v, icon]) => ({ value: v, label: t(`form.column.width.${v}`), icon }))}
                  />
                </Labeled>
              </div>}
            </li>
          ))}
        </ul>
        <button
          type="button"
          onClick={() => set([...(field.columns ?? []), newColumn(field.columns ?? [], t("form.column.default", { n: (field.columns ?? []).length + 1 }))])}
          className="flex w-full items-center justify-center gap-1.5 rounded-lg border border-dashed border-border px-3 py-2 text-sm text-muted hover:border-accent hover:text-accent"
        >
          <Plus size={14} aria-hidden />
          {t("form.column.add")}
        </button>
      </SettingsBlock>
      {!plain && <div className="grid gap-3 md:grid-cols-2">
        <SettingsBlock title={t("form.table.look")}>
          <div className="space-y-1.5">
          <Switch checked={field.show_header !== false} onChange={(show_header) => onChange({ show_header })} label={t("form.table.show_header")} />
          <Switch checked={field.striped !== false} onChange={(striped) => onChange({ striped })} label={t("form.table.striped")} />
          <Switch checked={!!field.compact} onChange={(compact) => onChange({ compact })} label={t("form.table.compact")} />
          </div>
        </SettingsBlock>
        <SettingsBlock title={t("form.table.select")}>
          <Segmented
            label={t("form.table.select")}
            value={mode}
            onChange={(select) => onChange({ select })}
            options={[
              { value: "none", label: t("form.table.select.none") },
              { value: "one", label: t("form.table.select.one") },
              { value: "many", label: t("form.table.select.many") },
            ]}
          />
        </SettingsBlock>
      </div>}
    </div>
  );
}

/**
 * Kreator formularza zadania manualnego (adaptacja xbpm `editor/formbuilder`): paleta rodzajów pól, płótno z sekcjami
 * (przeciąganie z palety i między miejscami), panel ustawień zaznaczonego pola i podgląd. Użytkownik wpisuje tylko
 * etykiety — klucze pól nadaje się z etykiet i nie są pokazywane.
 */
function FormBuilderInner({
  form,
  onChange,
  review,
  mode: purpose = "form",
  extra,
  object,
  record,
  layout,
  allowed,
  editOnly,
}: {
  /** właściciel formularza: pola dostają ikonę wartości w innych językach (odnośnik `<scope>:f:<klucz pola>:label`) */
  translateScope?: string;
  /** sam edytor, bez przełącznika na podgląd (ekran pokazuje formularz obok, np. w zakładce „Wartości”) */
  editOnly?: boolean;
  /** tylko te rodzaje pól w palecie (np. szablon formularza) */
  allowed?: FieldType[];
  /** pola obiektu: ta sama paleta i płótno, bez źródeł i ustawień zadania */
  record?: RecordMode;
  /** układ rekordu: paleta z polami obiektu, bez tworzenia i edycji pól */
  layout?: LayoutMode;
  form: Form;
  onChange: (f: Form) => void;
  /** blok podglądu i akceptacji: kroki jako źródła danych */
  review?: { steps: SourceStep[]; processId?: string; sourcePicker?: FieldSourcePicker };
  /** `params`: parametry wejściowe procesu, paleta tylko z polami danych, bez dodawania sekcji */
  mode?: "form" | "params";
  /** dodatkowa zawartość okna ustawień pola (np. źródło wartości parametru) */
  extra?: (field: FormField) => ReactNode;
  /** element „Obiekt” (tylko zadanie manualne): ustawienia w oknie pola i widok w podglądzie */
  object?: { settings: (field: FormField, patch: (p: Partial<FormField>) => void) => ReactNode; preview: (field: FormField) => ReactNode };
}) {
  const t = useT();
  const scope = useFormScope();
  const tref = (key: string, part: string) => (scope && key ? fieldRef(scope, key, part) : undefined);
  const [sel, setSel] = useState<Sel>(null);
  const [drag, setDrag] = useState<Drag>(null);
  const [mode, setMode] = useState<"edit" | "preview" | "sources">("edit");
  // widok „Źródła”: pole, którego źródło ustawiamy w panelu obok podglądu formularza
  const [sourceOf, setSourceOf] = useState<string | null>(null);
  const [advanced, setAdvanced] = useState(readAdvanced);
  // klucze opcji zapisane przed otwarciem kreatora: stałe, bo przebiegi mają już te wartości
  const [savedKeys] = useState(() => new Map(form.sections.flatMap((sec) => sec.fields).map((f) => [f.key, new Set(f.options.map((o) => o.key).filter(Boolean))])));
  // pole, w którym ktoś opisuje dla AI, jak ma wyglądać: wtedy bez „Stałej wartości” (wzajemnie się wykluczają)
  const [describing, setDescribing] = useState<string | null>(null);
  const offered = record ? RECORD_GROUPS : (purpose === "params" ? FIELD_GROUPS.filter((g) => g.id === "basic" || g.id === "data") : FIELD_GROUPS).map((g) => ({ ...g, types: g.types.filter((type) => (type !== "object" || !!object) && ((type !== "record" && type !== "file" && type !== "user" && type !== "group") || purpose === "params")) }));
  const groups = allowed ? offered.map((g) => ({ ...g, types: g.types.filter((type) => allowed.includes(type)) })).filter((g) => g.types.length > 0 || g.id === "layout") : offered;
  const [deletingSection, setDeletingSection] = useState<number | null>(null);
  const [preview, setPreview] = useState<Values>(() => initialValues(form));
  const editing = sel?.kind === "field" && form.sections[sel.pos.s]?.fields[sel.pos.f] ? { pos: sel.pos, field: form.sections[sel.pos.s]!.fields[sel.pos.f]! } : null;
  const found = layout ? [] : problems(form);
  const [fieldQuery, setFieldQuery] = useState("");
  const problemAt = (pos: Pos) => found.filter((p) => p.pos.s === pos.s && p.pos.f === pos.f).map((p) => t(`form.problem.${p.code}`));

  const defaultLabel = (type: FieldType) => t(type === "object" ? "form.type.object" : "form.field.default_label");
  /** Nowe pole: w obiekcie domyślnie niewymagane i bez flag. */
  const create = (type: FieldType): FormField => {
    const field = newField(form, type, defaultLabel(type), t("form.column.default", { n: 1 }));
    return record ? { ...field, required: false, unique: false, filterable: false, ref_object: "" } : field;
  };
  const addAt = (type: FieldType, s: number, index: number) => {
    const next = insertField(form, s, index, create(type));
    if (next === form) return;
    onChange(next);
  };
  /** Miejsce na element dodany kliknięciem w palecie: za zaznaczonym albo na końcu ostatniej sekcji. */
  const paletteSpot = () => {
    const s = sel ? (sel.kind === "field" ? sel.pos.s : sel.s) : form.sections.length - 1;
    return { s, index: sel?.kind === "field" ? sel.pos.f + 1 : (form.sections[s]?.fields.length ?? 0) };
  };
  const addFromPalette = (type: FieldType) => {
    const { s, index } = paletteSpot();
    addAt(type, s, index);
  };
  const placeAt = (key: string, s: number, index: number) => {
    const field = layout?.fields.find((f) => f.key === key);
    if (field && !findPos(form, key)) onChange(insertField(form, s, index, field));
  };
  const dropAt = (s: number, index: number) => {
    const current = drag;
    setDrag(null);
    if (current?.kind === "new") return addAt(current.type, s, index);
    if (current?.kind === "existing") return placeAt(current.key, s, index);
    if (current?.kind === "move") onChange(moveField(form, current.from, { s, f: index }));
  };
  /** Nowa sekcja na miejscu `at` i od razu zaznaczona (tytuł do wpisania). */
  const addSectionAt = (at: number) => {
    const next = insertSection(form, at);
    if (next === form) return;
    onChange(next);
    setSel({ kind: "section", s: Math.min(at, next.sections.length - 1) });
  };
  const dropSection = (at: number) => {
    const current = drag;
    setDrag(null);
    if (current?.kind === "new-section") return addSectionAt(at);
    if (current?.kind !== "section") return;
    onChange(moveSection(form, current.from, at));
    setSel(null);
  };


  /** Upuszczenie w konkretnej kolumnie ostatniego wiersza: puste komórki przed polem wypełniają odstępy. */
  const dropInColumn = (s: number, column: number) => {
    const current = drag;
    setDrag(null);
    const cols = form.sections[s]?.columns ?? 2;
    if (!isFieldDrag(current)) return;
    // obiekt nie ma pustych linii, więc upuszczenie w kolumnie dokłada pole na koniec sekcji
    if (record || layout || current.kind === "existing") return dropAt(s, form.sections[s]?.fields.length ?? 0);
    let base = form;
    let field: FormField | undefined;
    if (current.kind === "new") field = create(current.type);
    else {
      field = form.sections[current.from.s]?.fields[current.from.f];
      base = removeField(form, current.from);
    }
    if (!field) return;
    const n = base.sections[s]?.fields.length ?? 0;
    const gap = (column - (n % cols) + cols) % cols;
    let next = base;
    for (let i = 0; i < gap; i += 1) next = insertField(next, s, n + i, newField(next, "spacer", ""));
    next = insertField(next, s, n + gap, field);
    if (next !== base) onChange(next);
  };

  const sectionItem = (
    <li draggable data-palette="section" onDragStart={() => setDrag({ kind: "new-section" })} onDragEnd={() => setDrag(null)} className="cursor-grab rounded-lg border border-border bg-raised active:cursor-grabbing">
      <button type="button" aria-label={t("form.section.add")} onClick={() => addSectionAt(sel ? (sel.kind === "field" ? sel.pos.s : sel.s) + 1 : form.sections.length)} className="flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-left text-sm hover:bg-surface">
        <LayoutList size={15} aria-hidden className="shrink-0 text-accent" />
        {t("form.section.item")}
      </button>
    </li>
  );
  const related = record?.related;
  const relatedItem = related && (
    <li draggable={!related.disabledHint} data-palette="related" onDragStart={() => setDrag({ kind: "related" })} onDragEnd={() => setDrag(null)} className={cn("flex items-center rounded-lg border border-border bg-raised", !related.disabledHint && "cursor-grab active:cursor-grabbing")}>
      <button type="button" disabled={!!related.disabledHint} aria-label={t("form.add", { type: t("form.type.related") })} onClick={related.onAdd} className="flex min-w-0 flex-1 items-center gap-2 rounded-lg px-2 py-1.5 text-left text-sm hover:bg-surface disabled:opacity-50">
        <ListTree size={15} aria-hidden className="shrink-0 text-accent" />
        {t("form.type.related")}
      </button>
      {related.disabledHint && <InfoTip text={related.disabledHint} label={`${t("info.more")}: ${t("form.type.related")}`} />}
    </li>
  );
  const unplaced = layout ? layout.fields.filter((f) => !findPos(form, f.key)) : [];
  const needle = fieldQuery.trim().toLowerCase();
  const offeredFields = needle ? unplaced.filter((f) => f.label.toLowerCase().includes(needle) || f.key.includes(needle)) : unplaced;
  const layoutPalette = layout && (
    <Card title={t("form.palette")}>
      <nav aria-label={t("form.palette")} className="space-y-4">
        <section aria-label={t("obj.layout.palette_fields")}>
          {!layout.plain && <h4 className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-muted">{t("obj.layout.palette_fields")}</h4>}
          {unplaced.length >= SEARCH_FROM && <input type="search" aria-label={t("filter.search_field")} placeholder={t("filter.search_field")} value={fieldQuery} onChange={(e) => setFieldQuery(e.target.value)} className="mb-1.5 w-full rounded-md border border-field bg-surface px-2 py-1 text-sm" />}
          {unplaced.length === 0 && <p className="text-xs text-muted">{t("obj.layout.all_placed")}</p>}
          <ul className="space-y-1.5">
            {offeredFields.map((f) => {
              const Icon = TYPE_ICONS[f.type];
              return (
                <li key={f.key} draggable data-palette-field={f.key} onDragStart={() => setDrag({ kind: "existing", key: f.key })} onDragEnd={() => setDrag(null)} className="cursor-grab rounded-lg border border-border bg-raised active:cursor-grabbing">
                  <button type="button" aria-label={t("form.add", { type: f.label })} onClick={() => { const { s, index } = paletteSpot(); placeAt(f.key, s, index); }} className="flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-left text-sm hover:bg-surface">
                    <Icon size={15} aria-hidden className="shrink-0 text-accent" />
                    <span className="min-w-0 break-words">
                      {f.label}
                      {f.required && f.type !== "boolean" && <span aria-hidden> *</span>}
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
        </section>
        <section aria-label={t("form.group.layout")}>
          <h4 className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-muted">{t("form.group.layout")}</h4>
          <ul className="space-y-1.5">
            {sectionItem}
            {!layout.plain && <li draggable data-palette="image" onDragStart={() => setDrag({ kind: "new", type: "image" })} onDragEnd={() => setDrag(null)} className="cursor-grab rounded-lg border border-border bg-raised active:cursor-grabbing">
              <button type="button" aria-label={t("form.add", { type: t("form.type.image") })} onClick={() => addFromPalette("image")} className="flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-left text-sm hover:bg-surface">
                <ImageIcon size={15} aria-hidden className="shrink-0 text-accent" />
                {t("form.type.image")}
              </button>
            </li>}
          </ul>
        </section>
      </nav>
    </Card>
  );
  const palette = layoutPalette || (
    <Card title={t("form.palette")}>
      <nav aria-label={t("form.palette")} className="space-y-4">
        {purpose === "params" && <ul className="space-y-1.5">{sectionItem}</ul>}
        {groups.map((g) => (
          <section key={g.id} aria-label={t(`form.group.${g.id}`)}>
            <h4 className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-muted">{t(`form.group.${g.id}`)}</h4>
            <ul className="space-y-1.5">
              {g.id === "layout" && purpose !== "params" && sectionItem}
              {g.types.map((type) => {
                const Icon = TYPE_ICONS[type];
                // Ikona (i) tylko w palecie, przy polach grupy „Wynik”: co dają i skąd biorą wartość.
                const hint = g.id === "result" ? t(`form.type_hint.${type}`) : null;
                return (
                  <li key={type} draggable data-palette={type} onDragStart={() => setDrag({ kind: "new", type })} onDragEnd={() => setDrag(null)} className="flex cursor-grab items-center rounded-lg border border-border bg-raised active:cursor-grabbing">
                    <button type="button" aria-label={t("form.add", { type: t(`form.type.${type}`) })} onClick={() => addFromPalette(type)} className="flex min-w-0 flex-1 items-center gap-2 rounded-lg px-2 py-1.5 text-left text-sm hover:bg-surface">
                      <Icon size={15} aria-hidden className="shrink-0 text-accent" />
                      {t(`form.type.${type}`)}
                    </button>
                    {hint && <InfoTip text={hint} label={`${t("info.more")}: ${t(`form.type.${type}`)}`} />}
                  </li>
                );
              })}
              {g.id === "data" && relatedItem}
            </ul>
          </section>
        ))}
      </nav>
    </Card>
  );

  /** Ustawienia pola: w oknie otwieranym ikoną ołówka na elemencie (edycja elementu na kanwie jest wyjątkiem od podwidoków). */
  const recordSettings = (pos: Pos, field: FormField, mode: RecordMode) => (
    <div className="space-y-4">
      {mode.error?.(field) && (
        <p role="alert" className="text-sm text-danger">
          {mode.error(field)}
        </p>
      )}
      {field.type === "image" ? (
        <>
          <InputField label={t("image.alt")} value={field.label} translateRef={tref(field.key, "label")} onChange={(label) => onChange(updateField(form, pos, { label }))} />
          <ImageSetupField value={{ image_id: field.image_id ?? "", crop: field.crop ?? null, width: field.width ?? 0 }} alt={field.label} onChange={(v) => onChange(updateField(form, pos, v))} />
        </>
      ) : (
        <>
          <InputField label={t("form.field.label")} value={field.label} translateRef={tref(field.key, "label")} onChange={(label) => onChange(updateField(form, pos, { label }))} required error={field.label.trim() ? undefined : t("form.problem.label")} />
          {mode.settings(field, (patch) => onChange(updateField(form, pos, patch)))}
        </>
      )}
      {OPTION_TYPES.includes(field.type) && !(field as { record_type?: boolean }).record_type && <OptionsEditor fieldKey={field.key} options={field.options} advanced={false} showKeys={mode.showKeys} saved={savedKeys.get(field.key) ?? NO_KEYS} onChange={(options) => onChange(updateField(form, pos, { options }))} />}
      {problemAt(pos)
        .filter((m) => m !== t("form.problem.label"))
        .map((m) => (
          <p key={m} role="alert" className="text-xs text-danger">
            {m}
          </p>
        ))}
    </div>
  );

  const fieldSettings = (pos: Pos, field: FormField) => (
    <div className="grid gap-3 md:grid-cols-2">
      <InputField label={field.type === "image" ? t("image.alt") : t("form.field.label")} value={field.label} translateRef={field.type === "spacer" ? undefined : tref(field.key, "label")} onChange={(label) => onChange(updateField(form, pos, { label }))} required={field.type !== "spacer" && field.type !== "image"} error={problemAt(pos).includes(t("form.problem.label")) ? t("form.problem.label") : undefined} />
      {isInput(field) && purpose !== "params" && <InputField label={t("form.field.help")} value={field.help} translateRef={tref(field.key, "help")} onChange={(help) => onChange(updateField(form, pos, { help }))} />}
      {field.type === "record" && (
        <div className="space-y-1 md:col-span-2">
          <p className="text-sm text-muted">{t("record.object")}</p>
          <ObjectChoice value={field.object_id ?? ""} onChange={(object_id) => onChange(updateField(form, pos, { object_id }))} />
          {!field.object_id && <p className="text-xs text-danger">{t("form.problem.ref")}</p>}
        </div>
      )}
      {field.type === "image" && (
        <div className="md:col-span-2">
          <ImageSetupField value={{ image_id: field.image_id ?? "", crop: field.crop ?? null, width: field.width ?? 0 }} alt={field.label} onChange={(v) => onChange(updateField(form, pos, v))} />
        </div>
      )}
      {field.type === "object" && object && <div className="md:col-span-2">{object.settings(field, (patch) => onChange(updateField(form, pos, patch)))}</div>}
      {!advanced && AI_FIELD_TYPES.includes(field.type) && field.source !== "const" && (
        <div className="md:col-span-2">
          <AiFieldAssistant field={field} onApply={(patch) => onChange(updateField(form, pos, patch))} onDescribe={(on) => setDescribing(on ? field.key : null)} />
        </div>
      )}
      {(advanced || !review) && field.type === "info" && (
        <div className="space-y-2 md:col-span-2">
          {review && (
            <Segmented
              label={t("form.field.info_mode")}
              value={field.ai ? "ai" : "static"}
              onChange={(mode) => onChange(updateField(form, pos, mode === "ai" ? { ai: true } : { ai: false }))}
              options={[
                { value: "static", label: t("form.field.info_static") },
                { value: "ai", label: t("form.field.info_ai") },
              ]}
            />
          )}
          {field.ai ? (
            <TextArea label={t("form.field.info_ai_prompt")} value={field.prompt ?? ""} onChange={(prompt) => onChange(updateField(form, pos, { prompt }))} rows={4} />
          ) : (
            <RichTextField label={t("form.field.info")} value={field.value ?? ""} translateRef={tref(field.key, "value")} onChange={(value) => onChange(updateField(form, pos, { value }))} minRows={5} />
          )}
        </div>
      )}
      {field.type === "status" && (
        <div className="md:col-span-2">
          <StatusOptionsEditor options={field.options} onChange={(options) => onChange(updateField(form, pos, { options }))} />
        </div>
      )}
      {field.type === "amount" && <InputField label={t("form.amount.currency")} value={field.unit ?? ""} onChange={(unit) => onChange(updateField(form, pos, { unit }))} placeholder="DKK" />}
      {advanced && field.type === "number" && (
        <div className="md:col-span-2">
          <SettingsBlock title={t("form.number.range")}>
            <div className="grid gap-2 sm:grid-cols-4">
              <InputField label={t("form.number.min")} type="number" value={field.min == null ? "" : String(field.min)} onChange={(v) => onChange(updateField(form, pos, { min: v === "" ? null : Number(v) }))} />
              <InputField label={t("form.number.max")} type="number" value={field.max == null ? "" : String(field.max)} onChange={(v) => onChange(updateField(form, pos, { max: v === "" ? null : Number(v) }))} />
              <InputField label={t("form.number.step")} type="number" value={field.step_by == null ? "" : String(field.step_by)} onChange={(v) => onChange(updateField(form, pos, { step_by: v === "" ? null : Number(v) }))} />
              <InputField label={t("form.number.unit")} value={field.unit ?? ""} onChange={(unit) => onChange(updateField(form, pos, { unit }))} />
            </div>
            {field.min != null && field.max != null && field.min > field.max && (
              <p role="alert" className="text-xs text-danger">
                {t("form.problem.range")}
              </p>
            )}
          </SettingsBlock>
        </div>
      )}
      {advanced && field.type === "date" && (
        <div className="md:col-span-2">
          <SettingsBlock title={t("form.date.format")}>
            <Segmented
              label={t("form.date.format")}
              value={field.date_format ?? "date"}
              onChange={(date_format: DateFormat) => onChange(updateField(form, pos, { date_format, min_date: "", max_date: "" }))}
              options={(["date", "datetime", "time"] as const).map((v) => ({ value: v, label: t(`form.date.format.${v}`) }))}
            />
            <div className="grid gap-2 sm:grid-cols-2">
              <InputField label={t("form.date.min")} type={DATE_INPUT[field.date_format ?? "date"]} value={field.min_date ?? ""} onChange={(min_date) => onChange(updateField(form, pos, { min_date }))} />
              <InputField label={t("form.date.max")} type={DATE_INPUT[field.date_format ?? "date"]} value={field.max_date ?? ""} onChange={(max_date) => onChange(updateField(form, pos, { max_date }))} />
            </div>
          </SettingsBlock>
        </div>
      )}
      {advanced && (field.type === "text" || field.type === "textarea") && (
        <div className="md:col-span-2">
          <SettingsBlock title={t("form.text.limits")}>
            <div className="grid gap-2 sm:grid-cols-2">
              <InputField label={t("form.text.max_length")} type="number" value={field.max_length == null ? "" : String(field.max_length)} onChange={(v) => onChange(updateField(form, pos, { max_length: v === "" ? null : Number(v) }))} />
              <InputField label={t("form.text.pattern")} value={field.pattern ?? ""} onChange={(pattern) => onChange(updateField(form, pos, { pattern }))} />
            </div>
          </SettingsBlock>
        </div>
      )}
      {isInput(field) && field.type !== "boolean" && !form.read_only && <Switch checked={field.required} onChange={(required) => onChange(updateField(form, pos, { required }))} label={t("form.field.required")} />}
      {extra && isInput(field) && <div className="md:col-span-2">{extra(field)}</div>}
      {field.type === "table" && (
        <div className="md:col-span-2">
          <TableSettings plain={purpose === "params"} field={field} onChange={(patch) => onChange(updateField(form, pos, patch))} />
        </div>
      )}
      {OPTION_TYPES.includes(field.type) && (
        <div className="space-y-2 md:col-span-2">
          <OptionsEditor fieldKey={field.key} options={field.options} advanced={advanced} saved={savedKeys.get(field.key) ?? NO_KEYS} onChange={(options) => onChange(updateField(form, pos, { options }))} />
          {problemAt(pos)
            .filter((m) => m !== t("form.problem.label"))
            .map((m) => (
              <p key={m} role="alert" className="text-xs text-danger">
                {m}
              </p>
            ))}
        </div>
      )}
      {review && isInput(field) && (
        <div className="space-y-2 md:col-span-2">
          {problemAt(pos).includes(t("form.problem.no_source")) && (
            <p role="alert" className="text-xs text-danger">
              {t("form.problem.no_source")}
            </p>
          )}
          <FieldSourceEditor field={field} hideConst={describing === field.key && field.source !== "const"} steps={review.steps} processId={review.processId} readOnlyForm={!!form.read_only} sourcePicker={review.sourcePicker} onChange={(patch) => onChange(updateField(form, pos, patch))} constEditor={<RowsEditor field={field} onChange={(patch) => onChange(updateField(form, pos, patch))} />} />
        </div>
      )}
    </div>
  );

  const imageSettings = (pos: Pos, field: FormField) => (
    <div className="space-y-4">
      <InputField label={t("image.alt")} value={field.label} onChange={(label) => onChange(updateField(form, pos, { label }))} />
      <ImageSetupField value={{ image_id: field.image_id ?? "", crop: field.crop ?? null, width: field.width ?? 0 }} alt={field.label} onChange={(v) => onChange(updateField(form, pos, v))} />
    </div>
  );

  const sectionSettings = (s: number, section: { title: string; halign?: HAlign; valign?: VAlign; fields: FormField[] }) => (
    <div className="mb-2 flex flex-wrap items-end gap-3 rounded-lg border border-accent/40 bg-raised/40 p-3">
      <InputField className="min-w-48 flex-1" label={t("form.section.title")} value={section.title} translateRef={scope ? sectionRef(scope, s) : undefined} onChange={(title) => onChange(updateSection(form, s, { title }))} />
      {!layout?.plain && <>
      <div className="flex flex-col gap-1">
        <span className="text-sm text-muted">{t("form.section.halign")}</span>
      <Segmented<HAlign>
        label={t("form.section.halign")}
        value={section.halign ?? "left"}
        onChange={(halign) => onChange(updateSection(form, s, { halign }))}
        options={[
          { value: "left", label: t("form.section.halign.left"), icon: AlignStartVertical },
          { value: "center", label: t("form.section.halign.center"), icon: AlignCenterVertical },
          { value: "right", label: t("form.section.halign.right"), icon: AlignEndVertical },
        ]}
      />
      </div>
      <div className="flex flex-col gap-1">
        <span className="text-sm text-muted">{t("form.section.valign")}</span>
      <Segmented<VAlign>
        label={t("form.section.valign")}
        value={section.valign ?? "top"}
        onChange={(valign) => onChange(updateSection(form, s, { valign }))}
        options={[
          { value: "top", label: t("form.section.valign.top"), icon: AlignStartHorizontal },
          { value: "middle", label: t("form.section.valign.middle"), icon: AlignCenterHorizontal },
          { value: "bottom", label: t("form.section.valign.bottom"), icon: AlignEndHorizontal },
        ]}
      />
      </div>
      </>}
      <Button
        variant="ghost"
        aria-label={t("form.section.delete")}
        onClick={() => {
          if (section.fields.length > 0) return setDeletingSection(s);
          onChange(removeSection(form, s));
          setSel(null);
        }}
      >
        <Trash2 size={14} aria-hidden />
        {t("form.section.delete")}
      </Button>
    </div>
  );

  /** Opis źródła pola w podglądzie „Źródła”: „Wpisze człowiek”, „Analiza > NIP”, „Stała wartość: PL”… */
  const describeSource = (f: FormField, sourcePicker?: FieldSourcePicker): string | undefined => {
    if (!isInput(f)) return undefined;
    if (f.ai && f.source !== "const" && f.source !== "system") return t("form.source.ai");
    switch (f.source ?? "manual") {
      case "step":
      case "input":
        return sourcePicker ? sourcePicker.describe(f) : t(`form.source.${f.source}`);
      case "const":
        return f.value ? `${t("form.source.const")}: ${f.value}` : t("form.source.const");
      case "system":
        return t(`form.source.system.${f.part ?? "error_message"}`);
      default:
        return t("form.source.manual");
    }
  };

  /**
   * Widok „Źródła”: podgląd formularza na całą szerokość. Kliknięcie pola dzieli widok 3/5 (formularz) i 2/5 (źródło
   * tego pola), przełączanie pól nie zamyka panelu. Na wąskim ekranie panel jest pod formularzem.
   */
  const sourcesView = (r: NonNullable<typeof review>) => {
    const pos = sourceOf ? findPos(form, sourceOf) : null;
    const field = pos ? form.sections[pos.s]?.fields[pos.f] : undefined;
    return (
      <div className={cn("grid items-start gap-4", field && "lg:grid-cols-5")}>
        <div className={cn("min-w-0", field && "lg:col-span-3")}>
          <FormPickPreview form={form} label={t("form.sources")} picked={field?.key ?? null} onPick={(f) => isInput(f) && setSourceOf(f.key)} detail={(f) => describeSource(f, r.sourcePicker)} />
        </div>
        {field && pos && (
          <section aria-label={t("form.sources.of", { name: field.label })} className="min-w-0 space-y-3 rounded-lg border border-accent/40 bg-raised/40 p-3 lg:col-span-2">
            <div className="flex items-center gap-2">
              <h4 className="min-w-0 flex-1 truncate text-sm font-semibold">{field.label}</h4>
              <button type="button" aria-label={t("form.sources.close")} title={t("form.sources.close")} onClick={() => setSourceOf(null)} className={ICON_BTN}>
                <X size={14} aria-hidden />
              </button>
            </div>
            <FieldSourceEditor field={field} steps={r.steps} processId={r.processId} readOnlyForm={!!form.read_only} sourcePicker={r.sourcePicker} onChange={(patch) => onChange(updateField(form, pos, patch))} constEditor={<RowsEditor field={field} onChange={(patch) => onChange(updateField(form, pos, patch))} />} />
          </section>
        )}
      </div>
    );
  };

  /** Miejsce upuszczenia sekcji (nowej z palety albo przenoszonej) przed sekcją `at`. Widoczne tylko w czasie przeciągania sekcji. */
  const sectionDrop = (at: number) => (isSectionDrag(drag) ? <DropZone active onDrop={() => dropSection(at)} label={t("form.drop_here")} /> : null);

  const canvas = (
    <Card
      title={t("form.canvas")}
      actions={editOnly ? undefined : <><Segmented label={t("form.mode")} value={mode} onChange={(m) => { setMode(m); if (m === "preview") setPreview(initialValues(form)); }} options={[{ value: "edit", label: t("form.mode.edit") }, ...(review ? [{ value: "sources" as const, label: t("form.mode.sources") }] : []), { value: "preview", label: t("form.mode.preview") }]} /></>}
    >
      {mode === "preview" && layout ? (
        layout.preview()
      ) : mode === "preview" && record ? (
        record.preview()
      ) : mode === "preview" ? (
        <FormFill form={form} values={preview} onChange={setPreview} label={t("form.fill")} renderObject={object?.preview} />
      ) : mode === "sources" && review ? (
        sourcesView(review)
      ) : (
        <div className="space-y-4">
          {form.sections.map((sec, s) => {
            const sectionSelected = sel?.kind === "section" && sel.s === s;
            return (
              <div key={s} className="space-y-4">
              {sectionDrop(s)}
              <section aria-label={sec.title || t("form.section", { n: s + 1 })} data-section={s} className={cn("group/section rounded-lg border p-2", sectionSelected ? "border-accent" : "border-border", drag?.kind === "section" && drag.from === s && "opacity-40")}>
                <div className="mb-1 flex items-center justify-between gap-2">
                  {(
                    <span
                      draggable
                      role="button"
                      tabIndex={-1}
                      aria-label={t("form.section.move", { n: s + 1 })}
                      title={t("form.section.move", { n: s + 1 })}
                      onDragStart={(e) => {
                        const box = e.currentTarget.closest("section");
                        if (box) e.dataTransfer?.setDragImage(box, 12, 12);
                        setDrag({ kind: "section", from: s });
                      }}
                      onDragEnd={() => setDrag(null)}
                      className="shrink-0 cursor-grab text-muted active:cursor-grabbing"
                    >
                      <GripVertical size={14} aria-hidden />
                    </span>
                  )}
                  <input
                    type="text"
                    value={sec.title}
                    maxLength={record || layout ? 80 : 160}
                    onFocus={() => setSel({ kind: "section", s })}
                    onChange={(e) => onChange(updateSection(form, s, { title: e.target.value }))}
                    placeholder={t("form.section", { n: s + 1 })}
                    aria-label={t("form.section.title_of", { n: s + 1 })}
                    className="min-w-0 flex-1 rounded border border-transparent bg-transparent px-1 text-sm font-semibold hover:border-field focus:border-accent"
                  />
                  <span className="flex shrink-0 items-center gap-0.5 text-xs text-muted opacity-0 transition-opacity focus-within:opacity-100 group-hover/section:opacity-100">
                    <button type="button" disabled={(sec.columns ?? 2) <= 1} onClick={() => onChange(updateSection(form, s, { columns: Math.max(1, (sec.columns ?? 2) - 1) as Columns }))} aria-label={t("form.section.remove_column", { n: s + 1 })} title={t("form.section.remove_column", { n: s + 1 })} className="grid h-6 w-6 place-items-center rounded hover:bg-raised hover:text-text disabled:opacity-30">
                      <Minus size={13} aria-hidden />
                    </button>
                    <span aria-live="polite" className="min-w-14 text-center">
                      {t("form.section.columns_n", { count: sec.columns ?? 2 })}
                    </span>
                    <button type="button" disabled={(sec.columns ?? 2) >= MAX_COLUMNS} onClick={() => onChange(updateSection(form, s, { columns: Math.min(MAX_COLUMNS, (sec.columns ?? 2) + 1) as Columns }))} aria-label={t("form.section.add_column", { n: s + 1 })} title={t("form.section.add_column", { n: s + 1 })} className="grid h-6 w-6 place-items-center rounded hover:bg-raised hover:text-text disabled:opacity-30">
                      <Plus size={13} aria-hidden />
                    </button>
                    <button type="button" onClick={() => setSel({ kind: "section", s })} className="ml-1 rounded px-1 hover:text-accent" aria-label={t("form.section.select", { name: sec.title || t("form.section", { n: s + 1 }) })}>
                      {t("form.settings")}
                    </button>
                  </span>
                </div>
                {sectionSelected && sectionSettings(s, sec)}
                {sec.fields.length === 0 ? (
                  <DropZone tall active={isFieldDrag(drag)} onDrop={() => dropAt(s, 0)} label={t("form.drop_here")} />
                ) : (
                  <ul className={cn("grid gap-x-3", GRID_CLASS[sec.columns ?? 2], alignClass(sec))}>
                    {sec.fields.map((f, i) => {
                      const Icon = TYPE_ICONS[f.type];
                      const bad = problemAt({ s, f: i });
                      return (
                        <li key={f.key}>
                          <DropZone active={isFieldDrag(drag)} onDrop={() => dropAt(s, i)} />
                          <div
                            draggable
                            data-field={f.key}
                            onDragStart={() => setDrag({ kind: "move", from: { s, f: i } })}
                            onDragEnd={() => setDrag(null)}
                            className={cn("flex items-center gap-2 rounded-lg border bg-surface px-2 py-1.5", bad.length ? "border-warning/60" : "border-border")}
                          >
                            <GripVertical size={14} aria-hidden className="shrink-0 cursor-grab text-muted" />
                            <button type="button" aria-haspopup={layout && !layout.settings && f.type !== "image" ? undefined : "dialog"} onClick={() => setSel({ kind: "field", pos: { s, f: i } })} className="flex min-w-0 flex-1 items-center gap-2 text-left text-sm">
                              <Icon size={15} aria-hidden className="shrink-0 text-accent" />
                              <span className="min-w-0 flex-1 truncate">
                                {f.label || (f.type === "spacer" || f.type === "image" ? <span className="text-muted">{t(`form.type.${f.type}`)}</span> : <span className="text-warning">{t("form.problem.label")}</span>)}
                                {f.required && f.type !== "boolean" && <span aria-hidden> *</span>}
                              </span>
                              {f.label && <span className="shrink-0 text-xs text-muted">{t(`form.type.${f.type}`)}</span>}
                              {record?.detail?.(f)}
                            </button>
                            <span className="flex shrink-0 items-center gap-0.5">
                              {review && (isInput(f) || f.type === "object") && (
                                <button
                                  type="button"
                                  disabled={!!form.read_only}
                                  aria-pressed={!!form.read_only || f.editable === false}
                                  aria-label={t("form.field.lock")}
                                  title={t(form.read_only || f.editable === false ? "form.field.locked" : "form.field.lock")}
                                  onClick={() => onChange(updateField(form, { s, f: i }, { editable: f.editable === false }))}
                                  className={cn(ICON_BTN, (form.read_only || f.editable === false) && "text-accent")}
                                >
                                  {form.read_only || f.editable === false ? <Lock size={14} aria-hidden /> : <LockOpen size={14} aria-hidden />}
                                </button>
                              )}
                              {(!layout || layout.settings || f.type === "image") && (
                                <button type="button" aria-label={t("form.field.edit")} title={t("form.field.edit")} onClick={() => setSel({ kind: "field", pos: { s, f: i } })} className={ICON_BTN}>
                                  <Pencil size={14} aria-hidden />
                                </button>
                              )}
                              {!layout && (
                                <button type="button" aria-label={t("form.field.duplicate")} title={t("form.field.duplicate")} onClick={() => onChange(duplicateField(form, { s, f: i }, t("form.field.copy")))} className={ICON_BTN}>
                                  <Copy size={14} aria-hidden />
                                </button>
                              )}
                              <button type="button" aria-label={layout ? t("obj.layout.field_remove", { name: f.label }) : t("form.field.delete")} title={layout ? t("obj.layout.field_remove", { name: f.label }) : t("form.field.delete")} onClick={() => { onChange(removeField(form, { s, f: i })); setSel(null); }} className={cn(ICON_BTN, "hover:text-danger")}>
                                <Trash2 size={14} aria-hidden />
                              </button>
                            </span>
                          </div>
                          {record?.error?.(f) && <p className="px-2 pt-0.5 text-xs text-danger">{record.error(f)}</p>}
                          {bad.filter((m) => m !== t("form.problem.label")).map((m) => (
                            <p key={m} role="alert" className="px-2 pt-0.5 text-xs text-danger">
                              {m}
                            </p>
                          ))}
                        </li>
                      );
                    })}
                    {isFieldDrag(drag) && (sec.columns ?? 2) > 1 ? (
                      Array.from({ length: (sec.columns ?? 2) - (sec.fields.length % (sec.columns ?? 2)) }, (_, k) => {
                        const column = (sec.fields.length % (sec.columns ?? 2)) + k;
                        return (
                          <li key={`end-${column}`} className={column > 0 ? "hidden sm:block" : undefined}>
                            <DropZone active onDrop={() => dropInColumn(s, column)} />
                          </li>
                        );
                      })
                    ) : (
                      <li className="col-span-full">
                        <DropZone active={isFieldDrag(drag)} onDrop={() => dropAt(s, sec.fields.length)} />
                      </li>
                    )}
                  </ul>
                )}
              </section>
              </div>
            );
          })}
          {sectionDrop(form.sections.length)}
          {related?.blocks}
          {drag?.kind === "related" && (
            <DropZone
              tall
              active
              onDrop={() => {
                setDrag(null);
                related?.onAdd();
              }}
              label={t("form.drop_here")}
            />
          )}
        </div>
      )}
    </Card>
  );

  return (
    <div className={cn("grid items-start gap-4", mode !== "sources" && "lg:grid-cols-[13rem_minmax(0,1fr)]")}>
      {mode !== "sources" && palette}
      {canvas}
      {editing && (!layout || layout.settings || editing.field.type === "image") && (
        <Modal
          open
          onOpenChange={(o) => {
            if (o) return;
            setSel(null);
            setDescribing(null);
          }}
          icon={TYPE_ICONS[editing.field.type]}
          kicker={t(`form.type.${editing.field.type}`)}
          title={editing.field.label || t(`form.type.${editing.field.type}`)}
          actions={
            record || layout ? undefined : (
              <Switch
                checked={advanced}
                onChange={(on) => {
                  setAdvanced(on);
                  saveAdvanced(on);
                }}
                label={t("form.advanced")}
              />
            )
          }
        >
          {layout ? (editing.field.type === "image" ? imageSettings(editing.pos, editing.field) : layout.settings?.(editing.field, (p) => onChange(updateField(form, editing.pos, p)))) : record ? recordSettings(editing.pos, editing.field, record) : fieldSettings(editing.pos, editing.field)}
        </Modal>
      )}
      <ConfirmDialog
        open={deletingSection !== null}
        onOpenChange={(o) => !o && setDeletingSection(null)}
        title={t("form.section.delete_title")}
        message={t("form.section.delete_confirm", { count: form.sections[deletingSection ?? 0]?.fields.length ?? 0 })}
        confirmLabel={t("common.delete")}
        onConfirm={() => {
          if (deletingSection !== null) onChange(removeSection(form, deletingSection));
          setDeletingSection(null);
          setSel(null);
        }}
      />
    </div>
  );
}

/** Edytor formularza; z `translateScope` etykiety, podpowiedzi, opcje i kolumny można wpisać w innych językach. */
export function FormBuilder(props: Parameters<typeof FormBuilderInner>[0]) {
  return (
    <FormScopeProvider scope={props.translateScope}>
      <FormBuilderInner {...props} />
    </FormScopeProvider>
  );
}
