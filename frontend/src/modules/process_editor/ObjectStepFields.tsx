// SPDX-License-Identifier: LicenseRef-ABPM
import { ArrowDown, ArrowUp, Plus, X } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Button, Card, ChoiceList, conditionsOf, emptyFilter, FieldPickerDialog, FilterBuilder, InputField, PickerChoiceField, pruneFilter, Segmented, toFilterTree, type Choice, type FilterGroup, type PickerSource } from "@/modules/design_system";
import { allFields, type StepSamples } from "@/modules/forms";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import type { MatchRule, ProcessSpec, Step } from "./processApi";
import { describeSource, parseExpr, pathLabel } from "./sourceExpr";
import { listsIn, rowKeys } from "./listSources";
import { SourceButton, useSourceScope } from "./SourcePicker";

export interface ObjectField {
  key: string;
  label: string;
  type: string;
  unique: boolean;
  filterable?: boolean;
  required?: boolean;
  /** sekcja układu rekordu (puste = bez sekcji) */
  section?: string;
}
export interface ObjectItem {
  id: string;
  name: string;
  folder_id?: string | null;
  fields?: ObjectField[];
  /** układ rekordu: sekcje z liczbą kolumn */
  sections?: { title: string; columns?: number }[] | null;
}

/** Obiekty do wyboru w kroku: do 5 lista w miejscu, więcej okno z folderami i szukaniem. */
export const OBJECT_SOURCE: PickerSource<ObjectItem> = { path: "/objects", folderScope: "objects", toItem: (o) => ({ id: o.id, label: o.name, folder_id: o.folder_id }) };

/** Ustawienia kroku obiektowego (to, co zapisuje `Step`): obiekt, tryb, mapowanie pól i filtry. */
export interface ObjectDraft {
  object_id: string;
  record_mode: "create" | "upsert";
  record_key: string;
  record_keys: string[];
  /** jak szukać rekordu przy aktualizacji: pola dopasowania (prosto) albo reguły (zaawansowanie) */
  match_mode: "simple" | "advanced";
  record_match: MatchRule[];
  record_match_fallback: "create" | "skip" | "fail";
  record_map: Record<string, string>;
  record_rows: string;
  record_filters: FilterGroup;
  record_limit: string;
  /** odczyt: kolejność rekordów, `random` = losowe spośród pasujących */
  record_order: "default" | "random";
}

export const draftOf = (s: Step): ObjectDraft => ({
  object_id: s.object_id ?? "",
  record_mode: s.record_mode ?? "create",
  record_key: s.record_key ?? "",
  record_keys: s.record_keys ?? [],
  match_mode: s.record_match?.length ? "advanced" : "simple",
  record_match: (s.record_match ?? []).map((r) => ({ ...r, filters: toFilterTree(r.filters) })),
  record_match_fallback: s.record_match_fallback ?? "create",
  record_map: s.record_map ?? {},
  record_rows: s.record_rows ?? "",
  record_filters: toFilterTree(s.record_filters),
  record_limit: String(s.record_limit ?? 50),
  record_order: s.record_order ?? "default",
});

export function applyDraft(step: Step, d: ObjectDraft): Step {
  if (step.kind === "object_save") {
    const map = Object.fromEntries(Object.entries(d.record_map).filter(([, v]) => v));
    const advanced = d.record_mode === "upsert" && d.match_mode === "advanced" && d.record_match.length > 0;
    return { ...step, object_id: d.object_id || null, record_mode: d.record_mode, record_key: d.record_mode === "upsert" && !advanced ? d.record_key : "", record_keys: d.record_mode === "upsert" && !advanced ? d.record_keys.filter((k) => k !== d.record_key) : [], record_match: advanced ? d.record_match.map((r) => ({ ...r, filters: pruneFilter(r.filters) })) : [], record_match_fallback: advanced ? d.record_match_fallback : "create", record_map: map, record_rows: d.record_rows };
  }
  return { ...step, object_id: d.object_id || null, record_filters: pruneFilter(d.record_filters), record_limit: Math.min(200, Math.max(1, Number(d.record_limit) || 50)), record_order: d.record_order };
}

/** Kolumny wierszy do wyboru „Kolumna wiersza”: kolumny pola typu tabela albo pola obiektu z kroku odczytu. */
/** Dane kroków, które oddają listy (usługa, skrypt), z ostatniego przebiegu albo z przykładu odpowiedzi. */
function useListSamples(spec: ProcessSpec, stepId: string, on: boolean): Record<string, unknown> {
  const processId = useSourceScope()?.process.id;
  const [found, setFound] = useState<Record<string, unknown>>({});
  const ids = on ? spec.steps.filter((s) => s.id !== stepId && (s.kind === "service_call" || s.kind === "script")).map((s) => s.id).join(" ") : "";
  useEffect(() => {
    if (!processId || !ids) return setFound({});
    let live = true;
    const one = (id: string) =>
      api<StepSamples>(`/process-runs/step-samples?process_id=${encodeURIComponent(processId)}&step_id=${encodeURIComponent(id)}`).then(
        (r) => [id, r.data ?? r.tools[0]?.response] as const,
        () => [id, null] as const,
      );
    void Promise.all(ids.split(" ").map(one)).then((all) => live && setFound(Object.fromEntries(all)));
    return () => {
      live = false;
    };
  }, [processId, ids]);
  return found;
}

function useRowColumns(spec: ProcessSpec, rows: string, samples: Record<string, unknown>): { key: string; label: string }[] {
  const [objectColumns, setObjectColumns] = useState<{ key: string; label: string }[]>([]);
  const p = parseExpr(rows);
  const readStep = p?.kind === "result" ? spec.steps.find((s) => s.id === p.step && s.kind === "object_read") : undefined;
  const objectId = readStep?.object_id ?? "";
  useEffect(() => {
    if (!objectId) return setObjectColumns([]);
    api<ObjectItem>(`/objects/${objectId}`).then(
      (o) => setObjectColumns((o.fields ?? []).map((f) => ({ key: f.key, label: f.label }))),
      () => setObjectColumns([]),
    );
  }, [objectId]);
  if (p?.kind === "field") {
    const s = spec.steps.find((x) => x.id === p.step);
    const f = s?.form ? allFields(s.form).find((x) => x.key === p.key) : undefined;
    return (f?.columns ?? []).map((c) => ({ key: c.key, label: c.label }));
  }
  if (p?.kind === "data") {
    const list = listsIn(samples[p.step]).find((l) => l.path === p.path);
    return rowKeys(list?.rows ?? []).map((k) => ({ key: k, label: k }));
  }
  return objectColumns;
}

/** Klucz i dalsze pola dopasowania razem: backend przyjmuje klucz i do 5 dalszych pól. */
export const MAX_MATCH = 6;

const move = <T,>(list: T[], i: number, d: -1 | 1): T[] => {
  const j = i + d;
  if (j < 0 || j >= list.length) return list;
  const next = [...list];
  [next[i], next[j]] = [next[j] as T, next[i] as T];
  return next;
};

/** Pola dopasowania w kolejności szukania (klucz pierwszy). */
export const matchOf = (d: ObjectDraft): string[] => [...(d.record_key ? [d.record_key] : []), ...d.record_keys.filter((k) => k !== d.record_key)];

/** Uporządkowana lista pól dopasowania: dodawanie z okna z szukaniem, kolejność strzałkami, usuwanie. */
function MatchList({ fields, match, recentKey, onChange }: { fields: ObjectField[]; match: string[]; recentKey: string; onChange: (list: string[]) => void }) {
  const t = useT();
  const [picking, setPicking] = useState(false);
  const nameOf = (k: string) => fields.find((f) => f.key === k)?.label ?? k;
  const candidates = fields.filter((f) => (f.unique || f.filterable) && !match.includes(f.key)).map((f) => ({ key: f.key, label: f.label }));
  if (fields.length > 0 && fields.every((f) => !f.unique && !f.filterable)) return <p className="text-sm text-muted">{t("obj.step.no_unique")}</p>;
  return (
    <div className="space-y-2">
      {match.length === 0 ? (
        <p className="text-sm text-muted">{t("obj.step.match_empty")}</p>
      ) : (
        <ol aria-label={t("obj.step.match_list")} className="divide-y divide-border rounded-md border border-border">
          {match.map((k, i) => {
            const name = nameOf(k);
            return (
              <li key={k} className="flex items-center gap-2 px-2 py-1.5 text-sm">
                <span className="w-5 shrink-0 text-right text-xs text-muted">{i + 1}.</span>
                <span className="min-w-0 flex-1 truncate">{name}</span>
                <Button variant="ghost" className="h-7 w-7 p-0" aria-label={t("obj.step.match_up", { name })} disabled={i === 0} onClick={() => onChange(move(match, i, -1))}>
                  <ArrowUp size={14} aria-hidden />
                </Button>
                <Button variant="ghost" className="h-7 w-7 p-0" aria-label={t("obj.step.match_down", { name })} disabled={i === match.length - 1} onClick={() => onChange(move(match, i, 1))}>
                  <ArrowDown size={14} aria-hidden />
                </Button>
                <Button variant="ghost" className="h-7 w-7 p-0" aria-label={t("obj.step.match_remove", { name })} onClick={() => onChange(match.filter((x) => x !== k))}>
                  <X size={14} aria-hidden />
                </Button>
              </li>
            );
          })}
        </ol>
      )}
      {match.length < MAX_MATCH && candidates.length > 0 && (
        <Button onClick={() => setPicking(true)}>
          <Plus size={14} aria-hidden />
          {t("obj.step.match_add")}
        </Button>
      )}
      <FieldPickerDialog open={picking} onOpenChange={setPicking} fields={candidates} recentKey={`match.${recentKey}`} title={t("obj.step.match_add")} onPick={(k) => onChange([...match, k])} />
    </div>
  );
}

/** Najwięcej reguł zaawansowanego odszukania (jak w specyfikacji). */
export const MAX_RULES = 8;

const ON_ONE = ["update", "skip", "fail"] as const;
const ON_MANY = ["update_first", "fail", "next"] as const;
const FALLBACK = ["create", "skip", "fail"] as const;

/** „1 reguła”, „3 reguły”, „5 reguł”. */
export function rulesWord(n: number): string {
  if (n === 1) return "reguła";
  const d = n % 10;
  const h = n % 100;
  return d >= 2 && d <= 4 && (h < 10 || h >= 20) ? "reguły" : "reguł";
}

/** Podsumowanie trybu zaawansowanego: „3 reguły, na końcu dodaj nowy”. */
export const rulesSummary = (d: ObjectDraft, t: (k: string, p?: Record<string, string | number>) => string): string =>
  t("obj.step.sum.rules", { n: d.record_match.length, word: rulesWord(d.record_match.length), last: t(`obj.step.fallback_short.${d.record_match_fallback}`) });

/** Reguły z pól trybu prostego: każde pole dopasowania szuka po swojej wartości z mapowania. */
export const rulesFromKeys = (d: ObjectDraft): MatchRule[] =>
  matchOf(d).map((k) => ({ filters: { op: "and", items: [{ field: k, op: "eq", value: d.record_map[k] ?? "" }] }, on_one: "update", on_many: "update_first" }));

/** Segmented z widocznym podpisem nad przyciskami. */
function Labeled<T extends string>(props: { label: string; value: T; onChange: (v: T) => void; options: { value: T; label: string }[] }) {
  return (
    <div className="space-y-1">
      <p className="text-xs text-muted">{props.label}</p>
      <Segmented {...props} />
    </div>
  );
}

/**
 * Zaawansowane odszukanie rekordu jako mały przepływ: karty reguł jedna pod drugą połączone strzałką „Nie znaleziono”,
 * każda z warunkiem (wspólny edytor filtrów, wartości przez wybór źródła) i akcjami, na końcu co zrobić bez trafień.
 */
function RuleList({ draft, fields, spec, onChange }: { draft: ObjectDraft; fields: ObjectField[]; spec: ProcessSpec; onChange: (change: Partial<ObjectDraft>) => void }) {
  const t = useT();
  const rules = draft.record_match;
  const searchable = fields.filter((f) => f.unique || f.filterable).map((f) => ({ key: f.key, label: f.label }));
  const setRule = (i: number, patch: Partial<MatchRule>) => onChange({ record_match: rules.map((r, j) => (j === i ? { ...r, ...patch } : r)) });
  return (
    <ol aria-label={t("obj.step.rules")} className="space-y-1">
      {rules.map((rule, i) => (
        <li key={i} className="space-y-1">
          <section aria-label={t("obj.step.rule_title", { n: i + 1 })} className="space-y-3 rounded-lg border border-border p-3">
            <div className="flex items-center gap-1">
              <h4 className="flex-1 text-sm font-semibold">{t("obj.step.rule_title", { n: i + 1 })}</h4>
              <Button variant="ghost" className="h-7 w-7 p-0" aria-label={t("obj.step.rule_up", { n: i + 1 })} disabled={i === 0} onClick={() => onChange({ record_match: move(rules, i, -1) })}>
                <ArrowUp size={14} aria-hidden />
              </Button>
              <Button variant="ghost" className="h-7 w-7 p-0" aria-label={t("obj.step.rule_down", { n: i + 1 })} disabled={i === rules.length - 1} onClick={() => onChange({ record_match: move(rules, i, 1) })}>
                <ArrowDown size={14} aria-hidden />
              </Button>
              <Button variant="ghost" className="h-7 w-7 p-0" aria-label={t("obj.step.rule_remove", { n: i + 1 })} onClick={() => onChange({ record_match: rules.filter((_, j) => j !== i) })}>
                <X size={14} aria-hidden />
              </Button>
            </div>
            <FilterBuilder
              label={t("obj.step.rule_filters", { n: i + 1 })}
              fields={searchable}
              value={rule.filters}
              onChange={(filters) => setRule(i, { filters })}
              recentKey={`match.${draft.object_id}`}
              valueText={(v) => describeSource(String(v ?? ""), spec, t)}
              renderValue={(c, setValue, name) => <SourceButton label={name} value={String(c.value ?? "")} onChange={setValue} />}
            />
            <Labeled label={t("obj.step.rule_on_one")} value={rule.on_one} onChange={(on_one) => setRule(i, { on_one })} options={ON_ONE.map((v) => ({ value: v, label: t(`obj.step.on_one.${v}`) }))} />
            <Labeled label={t("obj.step.rule_on_many")} value={rule.on_many} onChange={(on_many) => setRule(i, { on_many })} options={ON_MANY.map((v) => ({ value: v, label: t(`obj.step.on_many.${v}`) }))} />
          </section>
          <p className="flex items-center gap-1 pl-4 text-xs text-muted" aria-hidden>
            <ArrowDown size={12} />
            {t("obj.step.rule_not_found")}
          </p>
        </li>
      ))}
      <li className="space-y-2">
        {rules.length < MAX_RULES && (
          <Button onClick={() => onChange({ record_match: [...rules, { filters: emptyFilter(), on_one: "update", on_many: "update_first" }] })}>
            <Plus size={14} aria-hidden />
            {t("obj.step.rule_add")}
          </Button>
        )}
        <section aria-label={t("obj.step.fallback")} className="rounded-lg border border-dashed border-border p-3">
          <Labeled label={t("obj.step.fallback")} value={draft.record_match_fallback} onChange={(record_match_fallback) => onChange({ record_match_fallback })} options={FALLBACK.map((v) => ({ value: v, label: t(`obj.step.fallback.${v}`) }))} />
        </section>
      </li>
    </ol>
  );
}

/**
 * Ustawienia kroku obiektowego w zwijanych sekcjach (stan zwinięcia pamiętany per rodzaj kroku), każda z podsumowaniem
 * w nagłówku. Zapis: obiekt, co zrobić z rekordem, jak go znaleźć, ile rekordów, wartości pól (tylko uzupełnione,
 * wymagane i pola dopasowania, reszta przez „Dodaj pole”). Odczyt: obiekt, filtry, limit.
 */
export function ObjectStepFields({ spec, step, draft, setDraft }: { spec: ProcessSpec; step: Step; draft: ObjectDraft; setDraft: (d: ObjectDraft) => void }) {
  const t = useT();
  const [objectName, setObjectName] = useState<string | undefined>();
  const [fields, setFields] = useState<ObjectField[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [rowsMode, setRowsMode] = useState(!!draft.record_rows);
  const [extra, setExtra] = useState<string[]>([]);
  const [pickingValue, setPickingValue] = useState(false);
  const save = step.kind === "object_save";
  const listSamples = useListSamples(spec, step.id, save && rowsMode);
  const rowColumns = useRowColumns(spec, save ? draft.record_rows : "", listSamples);
  const cardKey = `step.${step.kind}`;
  useEffect(() => {
    if (!draft.object_id) {
      setFields([]);
      return;
    }
    api<ObjectItem>(`/objects/${draft.object_id}`).then(
      (o) => {
        setFields(o.fields ?? []);
        setObjectName(o.name);
      },
      (e: unknown) => setError(humanMessage(e)),
    );
  }, [draft.object_id]);
  const set = (change: Partial<ObjectDraft>) => setDraft({ ...draft, ...change });
  const nameOf = (k: string) => fields.find((f) => f.key === k)?.label ?? k;
  const match = matchOf(draft);
  const advanced = draft.match_mode === "advanced";
  const setMatch = (list: string[]) => set({ record_key: list[0] ?? "", record_keys: list.slice(1) });

  // wiersze: tylko to, co rzeczywiście jest listą (pola typu tabela i rekordy odczytane z obiektu)
  const rowChoices = useMemo(() => {
    const out: Choice[] = [];
    for (const s of spec.steps) {
      if (s.id === step.id) continue;
      if (s.kind === "object_read") out.push({ value: `step:${s.id}`, label: t("obj.step.rows_table", { name: s.title }) });
      for (const l of listsIn(listSamples[s.id])) out.push({ value: `data:${s.id}${l.path ? `.${l.path}` : ""}`, label: t("obj.step.rows_table", { name: [s.title, ...pathLabel(l.path)].join(" > ") }) });
      if (s.form) for (const f of allFields(s.form)) if (f.type === "table" && f.key) out.push({ value: `field:${s.id}.${f.key}`, label: t("obj.step.rows_table", { name: `${s.title}: ${f.label}` }) });
    }
    if (draft.record_rows && !out.some((c) => c.value === draft.record_rows)) out.push({ value: draft.record_rows, label: t("obj.step.rows_table", { name: describeSource(draft.record_rows, spec, t) }) });
    return out;
  }, [spec, step.id, draft.record_rows, listSamples, t]);
  const rowsLabel = rowChoices.find((c) => c.value === draft.record_rows)?.label;

  const ruleFields = new Set(draft.record_match.flatMap((r) => conditionsOf(r.filters).map((c) => c.field)));
  const shown = fields.filter((f) => draft.record_map[f.key] || f.required || (draft.record_mode === "upsert" && (advanced ? ruleFields.has(f.key) : match.includes(f.key))) || extra.includes(f.key));
  const filled = fields.filter((f) => draft.record_map[f.key]).length;
  const hidden = fields.filter((f) => !shown.includes(f)).map((f) => ({ key: f.key, label: f.label }));

  const objectCard = (
    <Card title={t("obj.step.sec.object")} collapseKey={`${cardKey}.object`} summary={objectName ?? t("obj.step.sum.no_object")}>
      {error && <p className="text-sm text-danger">{error}</p>}
      <p className="text-sm text-muted">{t("obj.step.object")}</p>
      <PickerChoiceField label={t("obj.step.object")} source={OBJECT_SOURCE} value={draft.object_id || null} currentLabel={objectName} onChange={(v) => { setExtra([]); set({ object_id: v, record_map: {}, record_key: "", record_keys: [], record_filters: emptyFilter() }); }} empty={<p className="text-sm text-muted">{t("obj.step.none")}</p>} />
    </Card>
  );
  if (!save) {
    const conditions = conditionsOf(draft.record_filters).length;
    return (
      <div className="space-y-4">
        {objectCard}
        {draft.object_id && (
          <>
            <Card title={t("obj.step.sec.filters")} collapseKey={`${cardKey}.filters`} summary={conditions ? t("obj.step.sum.filters", { n: conditions }) : t("obj.step.sum.no_filters")}>
              <FilterBuilder
                label={t("obj.step.filters")}
                fields={fields.map((o) => ({ key: o.key, label: o.label }))}
                value={draft.record_filters}
                onChange={(record_filters) => set({ record_filters })}
                recentKey={draft.object_id}
                valueText={(v) => describeSource(String(v ?? ""), spec, t)}
                renderValue={(c, setValue, name) => <SourceButton label={name} value={String(c.value ?? "")} onChange={setValue} />}
              />
            </Card>
            <Card title={t("obj.step.sec.limit")} collapseKey={`${cardKey}.limit`} summary={[t("obj.step.sum.limit", { n: draft.record_limit }), draft.record_order === "random" ? t("obj.step.sum.random") : ""].filter(Boolean).join(", ")}>
              <InputField className="max-w-xs" type="number" label={t("obj.step.limit")} value={draft.record_limit} onChange={(v) => set({ record_limit: v })} />
              <Segmented<"default" | "random">
                label={t("obj.step.order")}
                value={draft.record_order}
                onChange={(record_order) => set({ record_order })}
                options={[
                  { value: "default", label: t("obj.step.order.default") },
                  { value: "random", label: t("obj.step.order.random") },
                ]}
              />
            </Card>
          </>
        )}
      </div>
    );
  }
  const actionSummary = draft.record_mode === "create" ? t("obj.step.sum.create") : advanced ? `${t("obj.step.sum.upsert_short")}, ${rulesSummary(draft, t)}` : match.length ? t("obj.step.sum.upsert", { keys: match.map(nameOf).join(t("obj.step.sum.then")) }) : t("obj.step.sum.upsert_nokey");
  return (
    <div className="space-y-4">
      {objectCard}
      {draft.object_id && (
        <>
          <Card title={t("obj.step.sec.action")} collapseKey={`${cardKey}.action`} summary={actionSummary}>
            <ChoiceList label={t("obj.step.mode")} value={draft.record_mode} onChange={(v) => set({ record_mode: v === "upsert" ? "upsert" : "create" })} choices={[{ value: "create", label: t("obj.step.mode_create") }, { value: "upsert", label: t("obj.step.mode_upsert") }]} />
          </Card>
          {draft.record_mode === "upsert" && (
            <Card title={t("obj.step.sec.match")} collapseKey={`${cardKey}.match`} info={t(advanced ? "obj.step.rules_hint" : "obj.step.more_keys_hint")} summary={advanced ? rulesSummary(draft, t) : match.length ? match.map(nameOf).join(t("obj.step.sum.then")) : t("obj.step.sum.upsert_nokey")}>
              <Segmented<"simple" | "advanced">
                label={t("obj.step.match_mode")}
                value={draft.match_mode}
                onChange={(m) => set({ match_mode: m, ...(m === "advanced" && draft.record_match.length === 0 ? { record_match: rulesFromKeys(draft) } : {}) })}
                options={[
                  { value: "simple", label: t("obj.step.match_simple") },
                  { value: "advanced", label: t("obj.step.match_advanced") },
                ]}
              />
              {advanced ? <RuleList draft={draft} fields={fields} spec={spec} onChange={set} /> : <MatchList fields={fields} match={match} recentKey={draft.object_id} onChange={setMatch} />}
            </Card>
          )}
          <Card title={t("obj.step.sec.count")} collapseKey={`${cardKey}.count`} summary={rowsMode ? (rowsLabel ? t("obj.step.sum.rows", { name: rowsLabel }) : t("obj.step.sum.rows_none")) : t("obj.step.sum.one")}>
            <ChoiceList
              label={t("obj.step.count")}
              value={rowsMode ? "rows" : "one"}
              onChange={(v) => {
                setRowsMode(v === "rows");
                if (v === "one") set({ record_rows: "" });
              }}
              choices={[{ value: "one", label: t("obj.step.count_one") }, { value: "rows", label: t("obj.step.count_rows") }]}
            />
            {rowsMode && (rowChoices.length > 0 ? <ChoiceList label={t("obj.step.rows")} value={draft.record_rows || null} onChange={(v) => set({ record_rows: v })} choices={rowChoices} /> : <p className="text-sm text-muted">{t("obj.step.rows_none")}</p>)}
          </Card>
          <Card title={t("obj.step.sec.values")} collapseKey={`${cardKey}.values`} summary={t("obj.step.values_sum", { filled, total: fields.length })}>
            {shown.length === 0 && <p className="text-sm text-muted">{t("obj.step.values_empty")}</p>}
            {shown.length > 0 && (
              <div className="space-y-2">
                {shown.map((f) => {
                  const fixed = f.required || (draft.record_mode === "upsert" && match.includes(f.key));
                  return (
                    <div key={f.key} className="grid grid-cols-[minmax(0,1fr)_minmax(0,2fr)_1.75rem] items-center gap-2">
                      <span className="truncate text-sm">
                        {f.label}
                        {f.required && <span className="text-danger"> *</span>}
                      </span>
                      <SourceButton label={f.label} value={draft.record_map[f.key] ?? ""} rows={rowsMode && draft.record_rows ? rowColumns : undefined} onChange={(v) => set({ record_map: { ...draft.record_map, [f.key]: v } })} />
                      {!fixed && (
                        <Button
                          variant="ghost"
                          className="h-7 w-7 p-0"
                          aria-label={t("obj.step.values_remove", { name: f.label })}
                          onClick={() => {
                            setExtra(extra.filter((k) => k !== f.key));
                            const rest = Object.fromEntries(Object.entries(draft.record_map).filter(([k]) => k !== f.key));
                            set({ record_map: rest });
                          }}
                        >
                          <X size={14} aria-hidden />
                        </Button>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
            {hidden.length > 0 && (
              <Button onClick={() => setPickingValue(true)}>
                <Plus size={14} aria-hidden />
                {t("obj.step.values_add")}
              </Button>
            )}
            <FieldPickerDialog open={pickingValue} onOpenChange={setPickingValue} fields={hidden} recentKey={`values.${draft.object_id}`} title={t("obj.step.values_pick")} onPick={(k) => setExtra([...extra, k])} />
          </Card>
        </>
      )}
    </div>
  );
}
