// SPDX-License-Identifier: LicenseRef-ABPM
import { ChevronDown, ChevronRight, Filter as FilterIcon, ListPlus, Plus, Search, Trash2 } from "lucide-react";
import { useMemo, useState, type ReactNode } from "react";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import { Button } from "./Button";
import { InputField } from "./InputField";
import { Modal } from "./Modal";
import { Segmented } from "./Segmented";
import {
  conditionsOf,
  depthOf,
  describeFilter,
  isGroup,
  MAX_CONDITIONS,
  opsFor,
  OP_SYMBOLS,
  UNARY_OPS,
  MAX_DEPTH,
  type FilterCondition,
  type FilterGroup,
  type FilterItem,
} from "./filterExpr";

export interface FilterField {
  key: string;
  label: string;
  /** typ pola obiektu: zawęża listę porównań (bez typu wszystkie) */
  type?: string;
}

/** Edytor wartości warunku (np. źródło w kroku procesu), domyślnie pole tekstowe. */
export type FilterValueEditor = (c: FilterCondition, set: (value: unknown) => void, label: string) => ReactNode;

const RECENT_MAX = 5;
const FIELDS_SHOWN = 50;
const NO_OPS: string[] = [];

function readRecent(key: string): string[] {
  try {
    const raw = localStorage.getItem(`abpm.filter.recent.${key}`);
    return raw ? (JSON.parse(raw) as string[]) : [];
  } catch {
    return [];
  }
}

function pushRecent(key: string, field: string) {
  try {
    const next = [field, ...readRecent(key).filter((f) => f !== field)].slice(0, RECENT_MAX);
    localStorage.setItem(`abpm.filter.recent.${key}`, JSON.stringify(next));
  } catch {
    /* pamięć przeglądarki niedostępna: bez listy ostatnio używanych */
  }
}

/** Zmiana elementu drzewa pod ścieżką indeksów (pusta ścieżka = korzeń). */
function updateAt(g: FilterGroup, path: number[], fn: (item: FilterItem) => FilterItem | null): FilterGroup {
  if (path.length === 0) return (fn(g) as FilterGroup | null) ?? { op: g.op, items: [] };
  const [head, ...rest] = path;
  const items: FilterItem[] = [];
  g.items.forEach((item, i) => {
    if (i !== head) return void items.push(item);
    const next = rest.length === 0 ? fn(item) : isGroup(item) ? updateAt(item, rest, fn) : item;
    if (next) items.push(next);
  });
  return { ...g, items };
}

/** Okno wyboru pola: szukanie po nazwie, ostatnio używane na górze, bez pokazywania wszystkich pól naraz. */
export function FieldPickerDialog({ open, onOpenChange, fields, recentKey, onPick, title }: { open: boolean; onOpenChange: (o: boolean) => void; fields: FilterField[]; recentKey: string; onPick: (key: string) => void; title?: string }) {
  const t = useT();
  const [q, setQ] = useState("");
  const needle = q.trim().toLowerCase();
  const recent = useMemo(() => (open ? readRecent(recentKey).map((k) => fields.find((f) => f.key === k)).filter((f): f is FilterField => !!f) : []), [open, recentKey, fields]);
  const found = needle ? fields.filter((f) => f.label.toLowerCase().includes(needle) || f.key.toLowerCase().includes(needle)) : fields;
  const shown = found.slice(0, FIELDS_SHOWN);
  const pick = (key: string) => {
    pushRecent(recentKey, key);
    onPick(key);
    onOpenChange(false);
    setQ("");
  };
  const row = (f: FilterField) => (
    <li key={f.key}>
      <button type="button" onClick={() => pick(f.key)} className="w-full rounded-md px-2 py-1.5 text-left text-sm hover:bg-raised">
        {f.label}
      </button>
    </li>
  );
  return (
    <Modal open={open} onOpenChange={onOpenChange} title={title ?? t("filter.pick_field")}>
      <div className="space-y-3">
        <label className="flex items-center gap-2 rounded-md border border-border px-2 py-1.5">
          <Search size={14} aria-hidden className="text-muted" />
          <input aria-label={t("filter.search_field")} placeholder={t("filter.search_field")} value={q} onChange={(e) => setQ(e.target.value)} className="min-w-0 flex-1 bg-transparent text-sm outline-none" />
        </label>
        {!needle && recent.length > 0 && (
          <section aria-label={t("filter.recent")}>
            <p className="mb-1 text-xs font-medium text-muted">{t("filter.recent")}</p>
            <ul className="divide-y divide-border">{recent.map(row)}</ul>
          </section>
        )}
        <section aria-label={t("filter.all_fields")}>
          {!needle && recent.length > 0 && <p className="mb-1 text-xs font-medium text-muted">{t("filter.all_fields")}</p>}
          {shown.length === 0 ? <p className="text-sm text-muted">{t("picker.no_results")}</p> : <ul className="divide-y divide-border">{shown.map(row)}</ul>}
          {found.length > shown.length && <p className="pt-1 text-xs text-muted">{t("filter.more_fields", { count: found.length - shown.length })}</p>}
        </section>
      </div>
    </Modal>
  );
}

interface Ctx {
  fields: FilterField[];
  labelOf: (key: string) => string;
  typeOf: (key: string) => string | undefined;
  describe: (g: FilterGroup) => string;
  renderValue?: FilterValueEditor;
  extraOps: string[];
  set: (path: number[], fn: (item: FilterItem) => FilterItem | null) => void;
  pickField: (path: number[]) => void;
  full: boolean;
  /** numer grupy w kolejności rysowania (etykiety „Warunek 2 w grupie 1”) */
  groupNo: Map<FilterGroup, number>;
}

function ConditionRow({ ctx, c, path, no, groupNo }: { ctx: Ctx; c: FilterCondition; path: number[]; no: number; groupNo: number }) {
  const t = useT();
  const name = t("filter.condition_in", { n: no, group: groupNo });
  const setCond = (patch: Partial<FilterCondition>) => ctx.set(path, (i) => ({ ...(i as FilterCondition), ...patch }));
  const ops: string[] = [...opsFor(c.field ? ctx.typeOf(c.field) : undefined), ...ctx.extraOps];
  return (
    <li role="group" aria-label={name} className="space-y-2 rounded-md border border-border bg-surface p-2.5">
      <div className="flex flex-wrap items-center gap-2">
        <Button aria-label={`${t("filter.field")}: ${name}`} onClick={() => ctx.pickField(path)} className="h-auto max-w-full justify-start text-left">
          <Search size={14} aria-hidden className="shrink-0" />
          <span className="min-w-0 whitespace-normal break-words">{c.field ? ctx.labelOf(c.field) : t("filter.choose_field")}</span>
        </Button>
        <span className="flex-1" />
        <Button variant="ghost" aria-label={`${t("common.delete")}: ${name}`} onClick={() => ctx.set(path, () => null)}>
          <Trash2 size={14} aria-hidden />
        </Button>
      </div>
      {c.field && <Segmented<string> label={`${t("filter.op")}: ${name}`} value={c.op} onChange={(op) => setCond({ op })} options={(ops.includes(c.op) ? ops : [...ops, c.op]).map((o) => ({ value: o, label: o === "contains" ? t("obj.op.contains") : UNARY_OPS.includes(o) ? t(`filter.op.${o}`) : (OP_SYMBOLS[o] ?? o) }))} />}
      {UNARY_OPS.includes(c.op) ? null : ctx.renderValue ? ctx.renderValue(c, (value) => setCond({ value }), `${t("filter.value")}: ${name}`) : <InputField label={`${t("filter.value")}: ${name}`} value={String(c.value ?? "")} onChange={(value) => setCond({ value })} />}
    </li>
  );
}

function GroupBox({ ctx, g, path, depth }: { ctx: Ctx; g: FilterGroup; path: number[]; depth: number }) {
  const t = useT();
  const no = ctx.groupNo.get(g) ?? 1;
  const name = t("filter.group", { n: no });
  const [folded, setFolded] = useState(false);
  let condNo = 0;
  return (
    <div role="group" aria-label={name} className={cn("space-y-2", depth > 0 && "rounded-md border-l-4 border-accent/50 bg-accent/5 py-2 pl-3 pr-2")}>
      <div className="flex flex-wrap items-center gap-2">
        {depth > 0 && (
          <button type="button" aria-expanded={!folded} aria-label={`${t(folded ? "filter.unfold" : "filter.fold")}: ${name}`} onClick={() => setFolded(!folded)} className="grid h-6 w-6 place-items-center rounded-md text-accent hover:bg-raised">
            {folded ? <ChevronRight size={14} aria-hidden /> : <ChevronDown size={14} aria-hidden />}
          </button>
        )}
        {depth > 0 && <span aria-hidden className="font-mono text-sm text-accent">(</span>}
        <Segmented<"and" | "or">
          label={`${t("filter.join")}: ${name}`}
          value={g.op}
          onChange={(op) => ctx.set(path, (i) => ({ ...(i as FilterGroup), op }))}
          options={[
            { value: "and", label: t("filter.and_all") },
            { value: "or", label: t("filter.or_any") },
          ]}
        />
        <span className="flex-1" />
        <Button disabled={ctx.full} aria-label={`${t("filter.add_condition")}: ${name}`} onClick={() => ctx.set(path, (i) => ({ ...(i as FilterGroup), items: [...(i as FilterGroup).items, { field: "", op: "eq", value: "" }] }))}>
          <Plus size={14} aria-hidden />
          {t("filter.add_condition")}
        </Button>
        {depth + 1 < MAX_DEPTH && (
          <Button disabled={ctx.full} aria-label={`${t("filter.add_group")}: ${name}`} onClick={() => ctx.set(path, (i) => ({ ...(i as FilterGroup), items: [...(i as FilterGroup).items, { op: g.op === "and" ? "or" : "and", items: [{ field: "", op: "eq", value: "" }] }] }))}>
            <ListPlus size={14} aria-hidden />
            {t("filter.add_group")}
          </Button>
        )}
        {depth > 0 && <span aria-hidden className="font-mono text-sm text-accent">)</span>}
        {depth > 0 && (
          <Button variant="ghost" aria-label={`${t("common.delete")}: ${name}`} onClick={() => ctx.set(path, () => null)}>
            <Trash2 size={14} aria-hidden />
          </Button>
        )}
      </div>
      {folded ? (
        <button type="button" onClick={() => setFolded(false)} className="block w-full break-words text-left text-sm text-muted hover:text-text">
          {ctx.describe(g) || t("filter.group_empty")}
        </button>
      ) : (
        <>
          {g.items.length === 0 && <p className="text-xs text-muted">{t("filter.group_empty")}</p>}
          <ul className="space-y-2">
            {g.items.map((item, i) =>
              isGroup(item) ? (
                <li key={i}>
                  <GroupBox ctx={ctx} g={item} path={[...path, i]} depth={depth + 1} />
                </li>
              ) : (
                <ConditionRow key={i} ctx={ctx} c={item} path={[...path, i]} no={++condNo} groupNo={no} />
              ),
            )}
          </ul>
        </>
      )}
    </div>
  );
}

/**
 * Wspólny edytor filtra rekordów (kroki procesu, komponenty stron, lista rekordów). W miejscu: wyrażenie czytelnym
 * tekstem w jednej linii i „Edytuj filtr”. W oknie: grupy I/LUB z nawiasami (do 4 poziomów, 50 warunków), pole
 * wybierane w osobnym oknie z szukaniem i ostatnio używanymi, wartość stała albo z `renderValue`.
 */
export function FilterBuilder({
  label,
  fields,
  value,
  onChange,
  renderValue,
  valueText = (v) => String(v ?? ""),
  recentKey = "default",
  empty,
  extraOps = NO_OPS,
}: {
  label: string;
  fields: FilterField[];
  value: FilterGroup;
  onChange: (next: FilterGroup) => void;
  renderValue?: FilterValueEditor;
  valueText?: (v: unknown) => string;
  /** klucz listy ostatnio używanych pól (np. id obiektu) */
  recentKey?: string;
  empty?: string;
  /** dodatkowe porównania, np. „puste” i „niepuste” w regułach */
  extraOps?: string[];
}) {
  const t = useT();
  const [open, setOpen] = useState(false);
  const [picking, setPicking] = useState<number[] | null>(null);
  const labels = useMemo(() => new Map(fields.map((f) => [f.key, f.label])), [fields]);
  const labelOf = (key: string) => labels.get(key) ?? key;
  const types = useMemo(() => new Map(fields.map((f) => [f.key, f.type])), [fields]);
  const describe = (g: FilterGroup) => describeFilter(g, labelOf, valueText, { and: t("filter.word.and"), or: t("filter.word.or"), contains: t("obj.op.contains"), missing: t("filter.choose_field"), ops: Object.fromEntries(extraOps.map((o) => [o, t(`filter.op.${o}`)])) });
  const text = describe(value);
  const groupNo = new Map<FilterGroup, number>();
  const number = (g: FilterGroup) => {
    groupNo.set(g, groupNo.size + 1);
    g.items.filter(isGroup).forEach(number);
  };
  number(value);
  const ctx: Ctx = {
    fields,
    labelOf,
    typeOf: (key) => types.get(key),
    describe,
    renderValue,
    extraOps,
    groupNo,
    full: conditionsOf(value).length >= MAX_CONDITIONS,
    set: (path, fn) => onChange(updateAt(value, path, fn)),
    pickField: setPicking,
  };
  return (
    <div className="space-y-1.5">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-sm text-muted">{label}</span>
        <Button aria-label={`${t("filter.edit")}: ${label}`} onClick={() => setOpen(true)} className="h-7 px-2 text-xs">
          <FilterIcon size={13} aria-hidden />
          {t("filter.edit")}
        </Button>
      </div>
      <p data-testid="filter-summary" className={cn("break-words rounded-md border border-border bg-raised px-2.5 py-1.5 text-sm", !text && "text-muted")}>
        {text || empty || t("filter.none")}
      </p>
      <Modal
        open={open}
        onOpenChange={setOpen}
        title={label}
        actions={
          <Button variant="primary" onClick={() => setOpen(false)}>
            {t("filter.done")}
          </Button>
        }
      >
        <div className="space-y-3">
          <p data-testid="filter-preview" className="sticky -top-5 z-10 -mx-1 break-words rounded-md border-2 border-accent/40 bg-surface px-3 py-2 text-sm shadow-sm">
            <span className="font-medium text-accent">{t("filter.preview")}: </span>
            {text || t("filter.none")}
          </p>
          {depthOf(value) > MAX_DEPTH && <p className="text-xs text-danger">{t("filter.too_deep")}</p>}
          <GroupBox ctx={ctx} g={value} path={[]} depth={0} />
        </div>
      </Modal>
      <FieldPickerDialog
        open={picking !== null}
        onOpenChange={(o) => !o && setPicking(null)}
        fields={fields}
        recentKey={recentKey}
        onPick={(field) => picking && ctx.set(picking, (i) => ({ ...(i as FilterCondition), field }))}
      />
    </div>
  );
}
