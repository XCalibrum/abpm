// SPDX-License-Identifier: LicenseRef-ABPM
import { AlarmClock, BarChart3, CalendarDays, GalleryHorizontal, SquareKanban, ClipboardPen, GanttChart, MessagesSquare, Puzzle, Columns3, LayoutDashboard, MousePointerClick, Copy, GripVertical, Hash, Image as ImageIcon, Minus, Pencil, Plus, Redo2, Undo2, SlidersHorizontal, Table2, Trash2, Type, UserSquare, Wand2, Eye, PanelTop, Megaphone, LayoutGrid, CircleHelp, PanelBottom, Search, type LucideIcon, Users } from "lucide-react";
import { Fragment, useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { useLocation, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { Button, LinkButton, Card, Page, ChoiceField, ChoiceList, ConfirmDialog, emptyFilter, FilterBuilder, FormPage, ImageSetupField, InfoTip, InputField, Modal, RichTextField, Segmented, Switch, VersionActions, VersionStatus, type Choice, IconField, TileIcon, useAutoSave } from "@/modules/design_system";
import { PresenceMark, SyncNotice, useTouched, useVersioned } from "@/modules/presence";
import { api, ApiError, humanMessage, type ApiIssue } from "@/shared/api";
import { cn } from "@/shared/cn";
import { useLocale, useT } from "@/shared/i18n";
import { PageServiceLink } from "./PageServiceLink";
import { usePaletteHeight } from "./usePaletteHeight";
import { ExternalBadge } from "@/modules/objects/ExternalBadge";
import { layoutOf, type ObjectSection } from "@/modules/objects/layout";
import { beforeLeading, COLUMNS_CLASS, duplicate, groupsOf, moveGroup, place, plainMarker, tidy, type Cell, type Group } from "./layout";
import { CHART_DEFAULTS, COMPONENT_TYPES, LINKING, METRICS, newComponent, problem, GUEST_EMAIL_PARAM, GUEST_PARAM, RECORD_PARAM, SITE_TYPES, type Component, type ComponentType, type Metric, type PageDetail } from "./pagesApi";
import { ButtonSettings, PageField } from "./NavSettings";
import { ChartSettings, ClockSettings, NumberFormatSettings } from "./ChartSettings";
import { CalendarSettings, GallerySettings, KanbanSettings, PrefillSettings } from "./AppSettings";
import { FieldsField } from "./FieldsField";
import { FormDesigner } from "./FormDesigner";
import { AddonSettings, inLocale, useAddonBlocks } from "./AddonBlock";
import { ChatSettings, FormSettings, LayoutField } from "./EmbedSettings";
import { TimelineSettings } from "./TimelineSettings";
import { componentTitleRef } from "./localize";
import { StyleDesigner, type StyleStep } from "./StyleDesigner";
import { PageHelper } from "./PageHelper";
import { DevicePreview } from "./DevicePreview";
import { SectionSettings, SiteSettings } from "./SiteSettings";
import { PageBody } from "./PageView";
import { PREVIEW } from "./StylePreview";

interface ObjField {
  key: string;
  label: string;
  type: string;
  date_format?: string;
  options?: { key: string; label: string }[];
}
interface ObjItem {
  id: string;
  name: string;
  external?: object | null;
}
const CONFIG = "/config/pages";

/** Pola wskazanego obiektu (pobierane raz na obiekt). */
function useFields(objectId: string | null): ObjField[] {
  const [fields, setFields] = useState<ObjField[]>([]);
  useEffect(() => {
    if (!objectId) {
      setFields([]);
      return;
    }
    api<{ fields: ObjField[] }>(`/objects/${objectId}`).then(
      (o) => setFields(o.fields),
      () => setFields([]),
    );
  }, [objectId]);
  return fields;
}

const fieldChoices = (fields: ObjField[], types?: string[]): Choice[] => fields.filter((f) => !types || types.includes(f.type)).map((f) => ({ value: f.key, label: f.label }));

/** Odcisk treści szkicu: porównuje to, co na ekranie, z tym, co w bazie (domyślne wartości się nie liczą). */
function draftKey(p: { name: string; description: string; components: Component[] }): string {
  const sorted = (v: unknown): unknown => (Array.isArray(v) ? v.map(sorted) : v && typeof v === "object" ? Object.fromEntries(Object.entries(v).sort(([a], [b]) => a.localeCompare(b)).map(([k, x]) => [k, sorted(x)])) : v);
  return JSON.stringify(sorted([p.name, p.description, p.components.map((c) => ({ ...c, column: c.column ?? 0 }))]));
}

/** Unikalna nazwa parametru filtra strony z klucza pola (nazwa API nie jest pokazywana w formularzu). */
export function paramFor(field: string, taken: string[]): string {
  const base = (field.toLowerCase().replace(/[^a-z0-9_]/g, "_").replace(/^[^a-z]+/, "") || "filtr").slice(0, 34);
  let name = base;
  for (let n = 2; taken.includes(name); n += 1) name = `${base}_${n}`;
  return name;
}

function ComponentSettings({ typeName, pageId, c, objects, params, onChange }: { typeName: string; pageId?: string; c: Component; objects: ObjItem[]; params: string[]; onChange: (patch: Partial<Component>) => void }) {
  const t = useT();
  const fields = useFields(c.object_id);
  const withObject = c.type !== "markdown" && c.type !== "section" && c.type !== "image" && c.type !== "clock" && c.type !== "chat" && c.type !== "addon" && c.type !== "button" && !SITE_TYPES.includes(c.type);
  const pick = (label: string, value: string, set: (v: string) => void, types?: string[], none?: string) => (
    <div className="space-y-1">
      <span className="text-sm text-muted">{label}</span>
      <ChoiceField modal label={label} value={value || (none ? "" : null)} onChange={set} choices={[...(none ? [{ value: "", label: none }] : []), ...fieldChoices(fields, types)]} />
    </div>
  );
  const filterFields = c.type === "filter" ? [c.field, ...c.columns].filter(Boolean) : [];
  const pageParams = params.filter((p) => p !== c.param);
  return (
    <div className="space-y-3">
      <InputField label={t(c.type === "button" ? "pages.c.button_label" : "pages.c.title")} translateRef={pageId && c.title ? componentTitleRef(pageId, c.id) : undefined} value={c.title} onChange={(v) => onChange({ title: v })} required={c.type === "section"} />
      {c.type === "section" && <SectionSettings pageId={pageId} c={c} onChange={onChange} />}
      {c.type === "image" && <ImageSetupField value={{ image_id: c.image_id, crop: c.crop, width: c.width }} alt={c.title} onChange={(v) => onChange(v)} />}
      {c.type === "clock" && <ClockSettings c={c} onChange={onChange} />}
      {c.type === "chat" && <ChatSettings c={c} onChange={onChange} />}
      {c.type === "addon" && <AddonSettings c={c} label={typeName} onChange={onChange} />}
      {c.type === "button" && <ButtonSettings c={c} params={params} onChange={onChange} />}
      {c.type === "markdown" && <RichTextField label={t("pages.c.text")} value={c.text} onChange={(v) => onChange({ text: v })} minRows={3} />}
      {withObject && (
        <div className="space-y-1">
          <span className="flex items-center gap-1.5 text-sm text-muted">
            {t("pages.c.object")}
            <InfoTip text={t(`pages.c.object_hint.${c.type}`)} label={t("pages.c.object")} />
          </span>
          <ChoiceField modal label={t("pages.c.object")} value={c.object_id} onChange={(v) => onChange({ object_id: v, filters: emptyFilter(), columns: [], sort: "", prefill: [], title_field: "", media_field: "", field: "", group_by: "", series_by: "", by_month: false, date_unit: "none", key_field: "", related: [], start_field: "", end_field: "", color_field: "", box: [], detail_columns: [], layout: "", sections: [], param: c.type === "form" ? "" : c.param })} choices={objects.map((o) => ({ value: o.id, label: o.name, detail: o.external ? <ExternalBadge /> : undefined }))} />
          {!c.object_id && <p className="text-xs text-muted">{t("pages.c.object_pick")}</p>}
        </div>
      )}
      {withObject && c.object_id && (
        <>
          {(c.type === "kpi" || c.type === "chart") && (
            <>
              <Segmented<Metric> label={t("pages.c.metric")} value={c.metric} onChange={(v) => onChange({ metric: v })} options={METRICS.map((m) => ({ value: m, label: t(`pages.metric.${m}`) }))} />
              {c.metric !== "count" && pick(t("pages.c.field"), c.field, (v) => onChange({ field: v }), ["number"])}
            </>
          )}
          {c.type === "kpi" && <NumberFormatSettings c={c} onChange={onChange} />}
          {c.type === "chart" && <ChartSettings c={c} fields={fields} onChange={onChange} />}
          {c.type === "timeline" && <TimelineSettings c={c} fields={fields} onChange={onChange} />}
          {c.type === "form" && <FormSettings pageId={pageId} c={c} fields={fields} params={params} onChange={onChange} />}
          {c.type === "form" && (c.form_mode ?? "create") === "create" && <PrefillSettings c={c} fields={fields} params={params} onChange={onChange} />}
          {c.type === "gallery" && <GallerySettings c={c} fields={fields} onChange={onChange} />}
          {c.type === "calendar" && <CalendarSettings c={c} fields={fields} onChange={onChange} />}
          {c.type === "kanban" && <KanbanSettings c={c} fields={fields} onChange={onChange} />}
          {c.type === "record" && <LayoutField objectId={c.object_id} value={c.layout ?? ""} onChange={(layout) => onChange({ layout })} />}
          {(c.type === "table" || (c.type === "record" && !c.layout)) && <FieldsField label={t("pages.c.columns")} fields={fields} value={c.columns} onChange={(columns) => onChange({ columns })} />}
          {c.type === "table" && (
            <>
              {pick(t("pages.c.sort"), c.sort, (v) => onChange({ sort: v }), undefined, t("pages.c.sort_none"))}
              <div className="flex flex-wrap items-end gap-4">
                {c.sort && <Switch checked={c.desc} onChange={(v) => onChange({ desc: v })} label={t("pages.c.desc")} />}
                <InputField className="w-32" type="number" label={t("pages.c.limit")} value={String(c.limit)} onChange={(v) => onChange({ limit: Math.min(200, Math.max(1, Number(v) || 20)) })} />
                <Switch checked={c.paginate} onChange={(v) => onChange({ paginate: v })} label={t("pages.c.paginate")} />
              </div>
            </>
          )}
          {c.type === "filter" && (
            <FieldsField
              label={t("pages.c.filter_fields")}
              empty={t("pages.c.filter_fields_none")}
              fields={fields}
              value={filterFields}
              onChange={([first = "", ...rest]) => onChange({ field: first, columns: rest, param: first && (!c.param || c.param === "klient" || c.param === paramFor(c.field, pageParams)) ? paramFor(first, pageParams) : c.param })}
            />
          )}
          {c.type === "record" && (
            <>
              <ChoiceList label={t("pages.c.form_record")} value={c.param || null} onChange={(v) => onChange({ param: v, ...(v === RECORD_PARAM ? { key_field: "" } : {}) })} choices={[{ value: RECORD_PARAM, label: t("pages.c.record_link") }, ...params.map((p) => ({ value: p, label: t("pages.c.form_record_param", { name: p }) }))]} />
              {c.param && c.param !== RECORD_PARAM && pick(t("pages.c.key_field"), c.key_field, (v) => onChange({ key_field: v }))}
            </>
          )}
          {c.type !== "filter" && c.type !== "record" && !(c.type === "form" && (c.form_mode ?? "create") === "create") && <Filters c={c} fields={fields} params={params} onChange={onChange} />}
          {c.type !== "button" && LINKING.includes(c.type) && <PageField label={t(c.type === "table" ? "pages.c.open_row" : c.type === "timeline" ? "pages.c.open_box" : c.type === "calendar" ? "pages.c.open_slot" : "pages.c.open_card")} value={c.open_page_id ?? ""} onChange={(open_page_id) => onChange({ open_page_id })} />}
        </>
      )}
    </div>
  );
}

/** Filtr komponentu: wyrażenie z grupami I/LUB i nawiasami, wartość stała albo parametr filtra strony. */
function Filters({ c, fields, params, onChange }: { c: Component; fields: ObjField[]; params: string[]; onChange: (patch: Partial<Component>) => void }) {
  const t = useT();
  const optionsOf = (key: string) => fields.find((f) => f.key === key)?.options ?? [];
  return (
    <div className="rounded-lg border-2 border-border bg-raised/60 p-3">
      <FilterBuilder
        label={t("pages.c.filters")}
        fields={fields.map((f) => ({ key: f.key, label: f.label, type: f.type }))}
        value={c.filters}
        onChange={(filters) => onChange({ filters })}
        recentKey={c.object_id ?? "pages"}
        empty={t("pages.c.filters_empty")}
        valueText={(v) => (v === `param:${RECORD_PARAM}` ? t("pages.c.record_link") : typeof v === "string" && v === `param:${GUEST_PARAM}` ? t("pages.c.use_guest") : v === `param:${GUEST_EMAIL_PARAM}` ? t("pages.c.use_guest_email") : typeof v === "string" && v.startsWith("param:") ? t("pages.c.param_value", { name: v.slice(6) }) : (fields.flatMap((f) => f.options ?? []).find((o) => o.key === v)?.label ?? String(v ?? "")))}
        renderValue={(f, setValue, name) => (
          <div className="space-y-1.5">
            {f.op !== "contains" && !String(f.value ?? "").startsWith("param:") && optionsOf(f.field).length > 0 ? (
              <ChoiceField modal label={name} value={String(f.value ?? "") || null} onChange={setValue} choices={optionsOf(f.field).map((o) => ({ value: o.key, label: o.label }))} />
            ) : (
              <InputField label={name} value={String(f.value ?? "")} onChange={setValue} />
            )}
            <div className="flex flex-wrap gap-1.5">
              {[...params, RECORD_PARAM, GUEST_PARAM, GUEST_EMAIL_PARAM].map((p) => (
                <button key={p} type="button" onClick={() => setValue(`param:${p}`)} className="rounded-full border border-field px-2.5 py-0.5 text-xs text-muted hover:border-accent hover:text-accent">
                  {p === RECORD_PARAM ? t("pages.c.use_record") : p === GUEST_PARAM ? t("pages.c.use_guest") : p === GUEST_EMAIL_PARAM ? t("pages.c.use_guest_email") : t("pages.c.use_param", { name: p })}
                </button>
              ))}
            </div>
          </div>
        )}
      />
    </div>
  );
}

const TYPE_ICONS: Record<ComponentType, LucideIcon> = {
  filter: SlidersHorizontal,
  kpi: Hash,
  chart: BarChart3,
  table: Table2,
  record: UserSquare,
  markdown: Type,
  image: ImageIcon,
  section: Columns3,
  clock: AlarmClock,
  timeline: GanttChart,
  chat: MessagesSquare,
  addon: Puzzle,
  form: ClipboardPen,
  button: MousePointerClick,
  gallery: GalleryHorizontal,
  calendar: CalendarDays,
  kanban: SquareKanban,
  style: Wand2,
  navbar: PanelTop,
  hero: Megaphone,
  cards: LayoutGrid,
  faq: CircleHelp,
  footer: PanelBottom,
};

/** Do porównywania w szukaniu: bez wielkości liter i polskich znaków. */
const fold = (s: string) => s.toLowerCase().replace(/ł/g, "l").normalize("NFD").replace(/\p{M}/gu, "");

function PaletteSearch({ value, onChange, focus }: { value: string; onChange: (v: string) => void; focus?: boolean }) {
  const t = useT();
  return (
    <label className="flex items-center gap-1.5 rounded-md border border-field bg-surface px-2 py-1.5 focus-within:border-accent">
      <Search size={14} className="shrink-0 text-muted" aria-hidden />
      {/* eslint-disable-next-line jsx-a11y/no-autofocus -- okno wyboru otwiera się po to, żeby wybrać */}
      <input type="search" autoFocus={focus} aria-label={t("pages.palette_search")} placeholder={t("pages.palette_search")} value={value} onChange={(e) => onChange(e.target.value)} onKeyDown={(e) => e.key === "Enter" && e.preventDefault()} className="min-w-0 flex-1 bg-transparent text-sm outline-none" />
    </label>
  );
}

/** Grupy palety. Klocki dodatków mają typ `addon`, więc stoją w „Działaniach” za czatem. */
const CATEGORIES: [string, ComponentType[]][] = [
  ["layout", ["section", "style"]],
  ["data", ["filter", "kpi", "chart", "table", "record"]],
  ["views", ["timeline", "calendar", "kanban", "gallery"]],
  ["actions", ["form", "button", "chat", "addon"]],
  ["content", ["markdown", "image", "clock"]],
  ["site", ["navbar", "hero", "cards", "faq", "footer"]],
];

interface PaletteEntry {
  key: string;
  type: ComponentType;
  label: string;
  hint: string;
  preset: Partial<Component>;
}

/** Jednowierszowy opis konfiguracji komponentu na kanwie (obiekt, miara, pola). */
function summaryOf(c: Component, objects: ObjItem[], t: (k: string, p?: Record<string, string | number>) => string): string {
  const obj = objects.find((o) => o.id === c.object_id)?.name ?? "";
  switch (c.type) {
    case "kpi":
      return `${t(`pages.metric.${c.metric}`)}${c.field ? `: ${c.field}` : ""} · ${obj}`;
    case "chart":
      return `${t(`pages.chart.${c.chart}`)} · ${obj}`;
    case "table":
      return `${obj}${c.columns.length ? ` · ${t("pages.c.columns_n", { n: c.columns.length })}` : ""}`;
    case "filter":
      return `${c.param} · ${c.field || "?"} · ${obj}`;
    case "record":
      return c.param === RECORD_PARAM ? `${t("pages.c.record_link")} · ${obj}` : `${c.key_field || "?"} = ${c.param} · ${obj}`;
    case "gallery":
      return `${t(`pages.gallery.view.${c.gallery_view ?? "grid"}`)} · ${obj}`;
    case "calendar":
      return `${t(`pages.calendar.${c.calendar_view ?? "week"}`)} · ${c.day_from ?? 8}:00 – ${c.day_to ?? 18}:00 · ${obj}`;
    case "kanban":
      return `${c.group_by || "?"} · ${obj}`;
    case "style":
      return t(c.css ? "pages.style.set" : "pages.style.none");
    case "button":
      return `${t(`pages.action.${c.action ?? "page"}`)}${c.action === "url" && c.url ? `: ${c.url}` : ""}`;
    case "section":
      return t("pages.c.columns_layout", { n: c.layout_columns });
    case "image":
      return c.title;
    case "timeline":
      return `${t(`pages.scale.${c.scale ?? "auto"}`)} · ${obj}`;
    case "chat":
      return t(c.show_history === false ? "pages.c.summary_chat" : "pages.c.summary_chat_history");
    case "addon":
      return "";
    case "form":
      return `${t(`pages.form_mode.${c.form_mode ?? "create"}`)} · ${obj}`;
    case "clock":
      return `${t(`pages.clock.${c.clock_style ?? "digital"}`)}${c.timezone ? ` · ${c.timezone}` : ""}`;
    case "navbar":
    case "hero":
    case "cards":
    case "faq":
    case "footer":
      return (c.items ?? []).map((i) => i.title).filter(Boolean).join(", ").slice(0, 80);
    default:
      return c.text.replace(/[#*_`>]/g, "").slice(0, 80);
  }
}

interface ObjectLayout {
  fields: { key: string; label: string; section?: string; type: string }[];
  sections?: ObjectSection[] | null;
}
const layoutCache = new Map<string, Promise<ObjectLayout | null>>();

/** Szkic rekordu: od razu sekcje i kolumny z definicji obiektu (etykiety pól bez danych). */
function RecordSketch({ c }: { c: Component }) {
  const [obj, setObj] = useState<ObjectLayout | null>(null);
  useEffect(() => {
    if (!c.object_id) return setObj(null);
    let stop = false;
    if (!layoutCache.has(c.object_id)) layoutCache.set(c.object_id, api<ObjectLayout>(`/objects/${c.object_id}?live=true`).catch(() => null));
    void layoutCache.get(c.object_id)?.then((o) => !stop && setObj(o));
    return () => void (stop = true);
  }, [c.object_id]);
  const bar = "rounded bg-accent/25";
  if (!obj)
    return (
      <div aria-hidden className="grid grid-cols-2 gap-2">
        {[0, 1, 2, 3].map((i) => (
          <span key={i} className={cn("h-2.5", bar)} />
        ))}
      </div>
    );
  const shown = obj.fields.filter((f) => c.columns.length === 0 || c.columns.includes(f.key));
  return (
    <div aria-hidden className="space-y-2">
      {layoutOf(shown, obj.sections)
        .filter((s) => s.fields.length > 0)
        .map((s, k) => (
          <div key={k} className="space-y-1">
            {s.title && <span className="block truncate border-b border-border text-[10px] font-semibold uppercase tracking-wide text-muted">{s.title}</span>}
            <div className={cn("grid gap-x-3 gap-y-1", COLUMNS_CLASS[s.columns])}>
              {s.fields.map((f) => (
                <span key={f.key} className="min-w-0">
                  <span className="block truncate text-[10px] text-muted">{f.label}</span>
                  <span className={cn("block h-2", bar)} />
                </span>
              ))}
            </div>
          </div>
        ))}
    </div>
  );
}

/** Szkic wykresu z opisem osi: co jest na osi X (grupy), a co na osi Y (miara). */
function ChartSketch({ c }: { c: Component }) {
  const t = useT();
  const fields = useFields(c.object_id);
  const labelOf = (k: string) => fields.find((f) => f.key === k)?.label ?? k;
  const bar = "rounded bg-accent/25";
  const v = { ...CHART_DEFAULTS, ...c };
  const unit = v.date_unit !== "none" ? v.date_unit : c.by_month ? "month" : "none";
  const x = c.group_by ? `${labelOf(c.group_by)}${unit !== "none" ? ` (${t(`pages.date_unit.${unit}`)})` : ""}` : "?";
  const y = `${t(`pages.metric.${c.metric}`)}${c.metric !== "count" && c.field ? `: ${labelOf(c.field)}` : ""}${v.series_by ? ` · ${t("pages.c.series_by")}: ${labelOf(v.series_by)}` : ""}`;
  const pie = c.chart === "pie" || c.chart === "donut";
  const shape = pie ? (
      <div aria-hidden className={cn("mx-auto h-16 w-16 rounded-full border-accent/30 border-t-accent/70", c.chart === "donut" ? "border-[10px]" : "border-[32px]")} />
    ) : c.chart === "line" || c.chart === "area" ? (
      <svg aria-hidden viewBox="0 0 100 30" className="h-16 w-full text-accent/60">
        {c.chart === "area" && <polygon fill="currentColor" fillOpacity="0.35" points="0,30 0,25 20,15 40,20 60,8 80,12 100,3 100,30" />}
        <polyline fill="none" stroke="currentColor" strokeWidth="2" points="0,25 20,15 40,20 60,8 80,12 100,3" />
      </svg>
    ) : c.chart === "bar" ? (
      <div aria-hidden className="space-y-1.5">
        {[90, 70, 45, 30].map((w, i) => (
          <span key={i} className={cn("block h-2.5", bar)} style={{ width: `${w}%` }} />
        ))}
      </div>
    ) : (
      <div aria-hidden className="flex h-16 items-end gap-2">
        {[60, 90, 40, 75, 55].map((h, i) => (
          <span key={i} className={cn("w-6", bar)} style={{ height: `${h}%` }} />
        ))}
      </div>
    );
  return (
    <div className="space-y-1">
      {shape}
      <p className="flex flex-wrap gap-x-3 text-[11px] text-muted">
        <span>
          {t(pie ? "pages.c.slices" : "pages.c.axis_x")}: <span className="text-text">{x}</span>
        </span>
        <span>
          {t(pie ? "pages.c.size" : "pages.c.axis_y")}: <span className="text-text">{y}</span>
        </span>
      </p>
    </div>
  );
}

/** Schematyczny podgląd komponentu (bez danych): kształt taki jak na stronie, żeby układ był czytelny. */
function Sketch({ c }: { c: Component }) {
  const bar = "rounded bg-accent/25";
  if (c.type === "section")
    return (
      <div aria-hidden className="flex gap-2">
        {Array.from({ length: c.layout_columns }, (_, i) => (
          <span key={i} className="h-6 flex-1 rounded border border-dashed border-accent/50 bg-accent/5" />
        ))}
      </div>
    );
  if (c.type === "kpi") return <div className="text-3xl font-semibold text-muted/60">{`${c.prefix ?? ""}123${c.suffix ?? ""}`}</div>;
  if (c.type === "clock")
    return c.clock_style === "analog" ? (
      <div aria-hidden className="relative mx-auto h-14 w-14 rounded-full border-2 border-accent/50">
        <span className="absolute left-1/2 top-2 h-5 w-0.5 -translate-x-1/2 bg-accent/60" />
        <span className="absolute left-1/2 top-1/2 h-0.5 w-4 bg-accent/60" />
      </div>
    ) : (
      <div className={cn("font-semibold tabular-nums text-muted/60", c.clock_style === "text" ? "text-base" : "text-3xl")}>{c.hour12 ? "2:30 PM" : "14:30"}</div>
    );
  if (c.type === "navbar" || c.type === "footer")
    return (
      <div aria-hidden className="flex items-center gap-2">
        <span className="h-3.5 w-12 rounded bg-accent/60" />
        {[0, 1, 2].map((i) => (
          <span key={i} className={cn("h-2.5 w-8", bar, i === 0 && "ml-auto")} />
        ))}
      </div>
    );
  if (c.type === "hero")
    return (
      <div aria-hidden className="space-y-1.5">
        <span className="block h-4 w-3/4 rounded bg-accent/50" />
        <span className={cn("block h-2.5 w-2/3", bar)} />
        <span className="block h-6 w-24 rounded-md bg-accent/40" />
      </div>
    );
  if (c.type === "cards" || c.type === "faq") {
    const cards = c.type === "cards";
    return (
      <div aria-hidden className={cn("grid gap-1.5", cards ? "grid-cols-3" : "grid-cols-1")}>
        {[0, 1, 2].map((i) => (
          <span key={i} className={cn(bar, cards ? "h-10" : "h-3")} />
        ))}
      </div>
    );
  }
  if (c.type === "button") return <div aria-hidden className="h-8 w-32 rounded-md bg-accent/40" />;
  if (c.type === "style")
    return (
      <div aria-hidden className="flex gap-1.5">
        {["bg-accent", "bg-success", "bg-warning", "bg-danger"].map((color) => (
          <span key={color} className={cn("h-6 w-6 rounded-full opacity-60", color)} />
        ))}
      </div>
    );
  if (c.type === "chart") return <ChartSketch c={c} />;
  if (c.type === "timeline")
    return (
      <div aria-hidden className="relative h-16">
        {[
          [5, 35, 0],
          [30, 30, 1],
          [55, 40, 0],
          [70, 25, 2],
        ].map(([left, width, lane], i) => (
          <span key={i} className={cn("absolute h-3.5", bar)} style={{ left: `${left}%`, width: `${width}%`, top: (lane ?? 0) * 20 + 4 }} />
        ))}
        <span className="absolute inset-y-0 left-[62%] border-l-2 border-danger/60" />
      </div>
    );
  if (c.type === "gallery" || c.type === "calendar" || c.type === "kanban") {
    const [cols, cells, look] = c.type === "gallery" ? ["grid-cols-4", 4, "aspect-video"] : c.type === "calendar" ? ["grid-cols-5", 15, "h-2.5"] : ["grid-cols-3", 6, "h-6"];
    return (
      <div aria-hidden className={cn("grid gap-1.5", cols)}>
        {Array.from({ length: cells }, (_, i) => (
          <span key={i} className={cn(bar, look)} />
        ))}
      </div>
    );
  }
  if (c.type === "table")
    return (
      <div aria-hidden className="space-y-1.5">
        {[0, 1, 2].map((i) => (
          <div key={i} className="flex gap-2">
            <span className={cn("h-2.5 flex-1", bar)} />
            <span className={cn("h-2.5 w-1/4", bar)} />
          </div>
        ))}
      </div>
    );
  if (c.type === "record" || c.type === "form") return <RecordSketch c={c} />;
  if (c.type === "chat" || c.type === "addon")
    return (
      <div aria-hidden className="space-y-1.5">
        <span className="block h-4 w-2/3 rounded-lg bg-raised" />
        <span className="ml-auto block h-4 w-1/2 rounded-lg bg-accent/25" />
        <span className="block h-6 w-full rounded-md border border-border" />
      </div>
    );
  if (c.type === "filter") return <div aria-hidden className="h-7 w-2/3 rounded-md border border-border bg-raised" />;
  return <div aria-hidden className="space-y-1.5"><span className={cn("block h-2.5 w-full", bar)} /><span className={cn("block h-2.5 w-2/3", bar)} /></div>;
}

/**
 * Builder stron w Konfiguracji (`/config/pages/new`, `/config/pages/:id`), jak Lightning App Builder: na środku kanwa z sekcjami,
 * z prawej paleta komponentów, która zostaje na ekranie przy przewijaniu. Sekcja to box z kolumnami, a każda kolumna to stos komponentów z własnym
 * polem do upuszczania (także w pustej kolumnie, np. od razu w prawej). Właściwości komponentu to podwidok (`?element=`).
 */
export function PageEditorPage() {
  const t = useT();
  const navigate = useNavigate();
  const { pageId = "new" } = useParams();
  const [urlParams, setUrlParams] = useSearchParams();
  const location = useLocation();
  const editing = pageId !== "new";
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [components, setComponents] = useState<Component[]>([]);
  /** historia zmian układu do cofania i ponawiania (Ctrl+Z, Ctrl+Y); zmiany w podwidoku właściwości to jeden krok */
  const [past, setPast] = useState<Component[][]>([]);
  const [future, setFuture] = useState<Component[][]>([]);
  const [objects, setObjects] = useState<ObjItem[]>([]);
  const [issues, setIssues] = useState<ApiIssue[]>([]);
  const [errors, setErrors] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [deleting, setDeleting] = useState(false);
  /** cofanie poleceń dla agenta od stylów: zostaje po wyjściu z podwidoku, do zamknięcia edytora */
  const [styleSteps, setStyleSteps] = useState<StyleStep[]>([]);
  const [pickAt, setPickAt] = useState<{ index: number; column: number } | null>(null);
  /** miejsce upuszczenia pod kursorem: przed/za komponentem albo pole kolumny */
  const [over, setOver] = useState<{ kind: "item"; index: number; after: boolean } | { kind: "cell"; key: string } | { kind: "section" } | { kind: "group"; index: number; after: boolean } | null>(null);
  const dragFrom = useRef<number | null>(null);
  const dragNew = useRef<ComponentType | null>(null);
  /** ustawienia początkowe przeciąganego klocka (który dodatek i klocek) */
  const dragPreset = useRef<Partial<Component>>({});
  const locale = useLocale();
  const addonBlocks = useAddonBlocks();
  const own = COMPONENT_TYPES.map((type) => ({ key: type as string, type, label: t(`pages.type.${type}`), hint: t(`pages.type_hint.${type}`), preset: {} as Partial<Component> }));
  const added = addonBlocks.map((b) => ({ key: `${b.addon_id}.${b.block}`, type: "addon" as ComponentType, label: inLocale(b.label, locale), hint: inLocale(b.hint, locale), preset: { addon_id: b.addon_id, block: b.block } as Partial<Component> }));
  const palette: PaletteEntry[] = [...own, ...added];
  const typeName = (c: Component) => palette.find((p) => p.type === c.type && (c.type !== "addon" || p.key === `${c.addon_id}.${c.block}`))?.label ?? t(`pages.type.${c.type}`);

  useEffect(() => {
    api<{ items: ObjItem[] }>("/objects?limit=100").then((r) => setObjects(r.items), () => setObjects([]));
  }, []);
  const [audit, setAudit] = useState<PageDetail | null>(null);
  const touched = useTouched();
  const show = useCallback((p: PageDetail) => {
    setAudit(p);
    setName(p.name);
    setDescription(p.description);
    setComponents(p.components.map((c) => ({ ...c, column: c.column ?? 0 })));
    // cofanie nie może wrócić do układu sprzed cudzej wersji
    setPast([]);
    setFuture([]);
    setStyleSteps([]);
    setIssues([]);
    setErrors([]);
    touched.reset();
  }, [touched]);
  const sync = useVersioned<PageDetail>({
    kind: "page",
    id: editing ? pageId : null,
    load: () => api<PageDetail>(`/pages/${pageId}?draft=true`),
    adopt: show,
    dirty: touched.dirty,
    same: setAudit,
    onError: (message) => setErrors([message]),
  });
  const { seen } = sync;
  useEffect(() => {
    if (!editing) return;
    api<PageDetail>(`/pages/${pageId}?draft=true`).then(
      (p) => {
        seen(p);
        show(p);
      },
      (e: unknown) => setErrors([humanMessage(e)]),
    );
  }, [editing, pageId, seen, show]);

  const snapshot = useCallback(() => {
    setPast((p) => [...p.slice(-49), components]);
    setFuture([]);
  }, [components]);
  /** Zmiana struktury strony z zapamiętaniem poprzedniego stanu. */
  const apply = (next: (all: Component[]) => Component[]) => {
    snapshot();
    setComponents((all) => tidy(next(all)));
  };
  const undo = useCallback(() => {
    const prev = past[past.length - 1];
    if (!prev) return;
    setPast(past.slice(0, -1));
    setFuture((f) => [components, ...f]);
    setComponents(prev);
  }, [past, components]);
  const redo = useCallback(() => {
    const next = future[0];
    if (!next) return;
    setFuture(future.slice(1));
    setPast((p) => [...p, components]);
    setComponents(next);
  }, [future, components]);
  /** pomocnik właśnie zmienia stronę: edytor jest tylko do oglądania */
  const [working, setWorking] = useState(false);
  const dragGroup = useRef<number | null>(null);
  const groups = groupsOf(components);
  const patch = (id: string, change: Partial<Component>) => setComponents((all) => all.map((c) => (c.id === id ? { ...c, ...change } : c)));
  const params = components.filter((c) => c.type === "filter" && c.param).map((c) => c.param);
  const dragging = () => dragNew.current !== null || dragFrom.current !== null;
  const resetDrag = () => {
    dragNew.current = null;
    dragFrom.current = null;
    dragGroup.current = null;
    setOver(null);
  };

  /** Liczba kolumn sekcji (przyciski - i +): komponenty z usuniętej kolumny przechodzą do ostatniej. */
  const setColumns = (g: Group, cols: number) => {
    const n = Math.max(1, Math.min(4, cols));
    apply((all) => all.map((c, i) => (i === g.headerIndex ? { ...c, layout_columns: n } : i > g.headerIndex && i < g.end && (c.column ?? 0) >= n ? { ...c, column: n - 1 } : c)));
  };
  /** Każdy komponent ustawia się na podwidoku (`?element=`). */
  const design = (id: string) =>
    setUrlParams(
      (p) => {
        p.set("element", id);
        return p;
      },
      { state: { fromCanvas: true } },
    );
  const canvasUrl = () => {
    const p = new URLSearchParams(urlParams);
    p.delete("element");
    p.delete("preview");
    return p.size ? `${location.pathname}?${p}` : location.pathname;
  };
  const closeDesign = () => ((location.state as { fromCanvas?: boolean } | null)?.fromCanvas ? navigate(-1) : navigate(canvasUrl(), { replace: true }));
  const designing = components.find((c) => c.id === urlParams.get("element") && c.type === "form") ?? null;
  const styling = components.find((c) => c.id === urlParams.get("element") && c.type === "style") ?? null;
  const siting = components.find((c) => c.id === urlParams.get("element") && SITE_TYPES.includes(c.type)) ?? null;
  const opened = components.find((c) => c.id === urlParams.get("element")) ?? null;
  const plain = opened && !designing && !styling && !siting ? opened : null;
  const previewing = urlParams.get("preview") === "1";
  const openPreview = () =>
    setUrlParams(
      (p) => {
        p.set("preview", "1");
        return p;
      },
      { state: { fromCanvas: true } },
    );
  /** Wstawia nowy komponent na pozycję listy, w kolumnie sekcji, i od razu otwiera jego właściwości. */
  const insertAt = (target: number, column: number, type: ComponentType, preset: Partial<Component> = {}) => {
    // strona ma jeden element „Style”: drugi raz otwiera istniejący
    const styled = type === "style" ? components.find((c) => c.type === "style") : undefined;
    if (styled) return design(styled.id);
    const made = { ...newComponent(type, components), ...preset };
    apply((all) => place(all, made, null, target, column));
    design(made.id);
  };
  /** Upuszczenie (z palety albo przeniesienie karty) na pozycję listy w kolumnie. */
  const dropAt = (target: number, column: number) => {
    const fresh = dragNew.current;
    const preset = dragPreset.current;
    const from = dragFrom.current;
    resetDrag();
    if (fresh) return fresh === "section" ? undefined : insertAt(target, column, fresh, preset);
    if (from === null) return;
    const moved = components[from];
    if (!moved || moved.type === "section") return;
    apply((all) => place(all, moved, from, target, column));
  };
  const addSection = () => insertAt(components.length, 0, "section");
  const addFromPalette = (type: ComponentType, preset: Partial<Component>) => {
    if (type === "section") return addSection();
    const last = groups[groups.length - 1];
    insertAt(last ? last.end : components.length, 0, type, preset);
  };

  // ---- pomocnik (agent zmienia szkic w rozmowie obok płótna)
  const [helperSlot, setHelperSlot] = useState<HTMLElement | null>(null);
  /** szkice sprzed kolejnych próśb do pomocnika, do cofnięcia jego zmian */
  const [helperUndo, setHelperUndo] = useState<PageDetail[]>([]);
  const changedLocally = !!audit && draftKey({ name, description, components }) !== draftKey(audit);
  const shownNow = useRef({ components, audit });
  shownNow.current = { components, audit };
  const asked = useRef(0);
  /** pokazuje szkic zmieniony przez pomocnika, cofanie w edytorze dalej działa */
  const take = (p: PageDetail) => {
    const before = shownNow.current.components;
    if (draftKey(p) !== draftKey({ ...shownNow.current.audit!, components: before })) {
      setPast((all) => [...all.slice(-49), before]);
      setFuture([]);
    }
    setAudit(p);
    setName(p.name);
    setDescription(p.description);
    setComponents(p.components.map((c) => ({ ...c, column: c.column ?? 0 })));
    setStyleSteps([]);
    setIssues([]);
    setErrors([]);
    sync.seen(p);
    touched.reset();
  };
  const refreshDraft = async () => {
    if (!editing || !shownNow.current.audit || touched.dirty()) return;
    const mine = ++asked.current;
    try {
      const fresh = await api<PageDetail>(`/pages/${pageId}?draft=true`);
      if (mine === asked.current) take(fresh);
    } catch (e) {
      setErrors([humanMessage(e)]);
    }
  };
  /** Zapisuje to, co na ekranie, żeby pomocnik pracował na tym samym. Nowa strona dostaje nazwę i adres. */
  const saveDraft = async (): Promise<string> => {
    const body = { name: name.trim() || t("pages.helper.new_name"), description, components };
    try {
      if (editing) {
        const saved = await sync.write((query) => api<PageDetail>(`/pages/${pageId}${query}`, { method: "PUT", body }));
        if (!saved) throw new Error(t("pages.helper.stale"));
        setAudit(saved);
        setName(saved.name);
        setComponents(saved.components.map((c) => ({ ...c, column: c.column ?? 0 })));
        touched.reset();
        return saved.id;
      }
      let saved: PageDetail | null = null;
      for (let n = 1; !saved; n += 1) {
        try {
          saved = await api<PageDetail>("/pages", { method: "POST", body: { ...body, name: n > 1 ? `${body.name} ${n}` : body.name } });
        } catch (e) {
          // domyślna nazwa bywa zajęta: bierzemy następną, nazwę wpisaną przez człowieka zostawiamy jemu
          if (name.trim() || n >= 50 || !(e instanceof ApiError && e.code === "pages.exists")) throw e;
        }
      }
      if (folder) await api(`/pages/${saved.id}/meta`, { method: "PATCH", body: { folder_id: folder } });
      navigate(`${CONFIG}/${saved.id}?helper=1`, { replace: true });
      return saved.id;
    } catch (e) {
      if (e instanceof ApiError) {
        setIssues(e.issues);
        throw new Error(t("pages.helper.save_failed", { reason: [e.message, ...e.issues.map((i) => i.message)].join(" ") }));
      }
      throw e;
    }
  };
  const beforeHelper = async () => {
    await sync.settle();
    if (changedLocally) await saveDraft();
    const now = await api<PageDetail>(`/pages/${pageId}?draft=true`);
    sync.seen(now);
    take(now);
    setHelperUndo((all) => [...all.slice(-19), now]);
  };
  const undoHelper = async () => {
    const back = helperUndo[helperUndo.length - 1];
    if (!back) return;
    const body = { name: back.name, description: back.description, components: back.components };
    try {
      const saved = await sync.write((query) => api<PageDetail>(`/pages/${pageId}${query}`, { method: "PUT", body }));
      if (!saved) return;
      take(saved);
      setHelperUndo((all) => all.slice(0, -1));
    } catch (e) {
      setErrors([humanMessage(e)]);
    }
  };
  const lastBefore = helperUndo[helperUndo.length - 1];
  const onHelperWorking = (now: boolean) => {
    setWorking(now);
    if (now) {
      setPickAt(null);
    } else if (working) void refreshDraft();
  };
  const locked = working ? { inert: "" as const, "aria-disabled": true } : {};
  const helper = (
    <PageHelper
      slot={helperSlot}
      pageId={editing ? pageId : ""}
      name={name || t("pages.new")}
      needsSave={changedLocally}
      canUndo={!!lastBefore && !changedLocally && !!audit && draftKey(audit) !== draftKey(lastBefore)}
      save={saveDraft}
      beforeSend={beforeHelper}
      onActivity={() => void refreshDraft()}
      onWorking={onHelperWorking}
      onUndo={() => void undoHelper()}
    />
  );
  const helperButton = <span ref={setHelperSlot} className="contents" />;

  const folder = urlParams.get("folder") ?? audit?.folder_id ?? null;
  const back = folder ? `${CONFIG}?folder=${folder}` : CONFIG;
  const submit = async () => {
    if (working) return false;
    setBusy(true);
    setIssues([]);
    try {
      const body = { name, description, components };
      const saved = await sync.write((query) => (editing ? api<PageDetail>(`/pages/${pageId}${query}`, { method: "PUT", body }) : api<PageDetail>("/pages", { method: "POST", body })));
      if (!saved) return false;
      if (editing) {
        setErrors([]);
        setAudit(saved);
        touched.reset();
        return true;
      }
      if (folder) await api(`/pages/${saved.id}/meta`, { method: "PATCH", body: { folder_id: folder } });
      navigate(back, { replace: true });
      return true;
    } catch (e) {
      setIssues(e instanceof ApiError ? e.issues : []);
      setErrors([humanMessage(e)]);
      return false;
    } finally {
      setBusy(false);
    }
  };
  const auto = useAutoSave(editing && !working && audit?.id === pageId ? [name, description, components] : null, () => submit());
  const overwrite = async () => {
    if (await sync.rebase()) await submit();
  };
  const remove = async () => {
    try {
      await api(`/pages/${pageId}`, { method: "DELETE" });
      navigate(back, { replace: true });
    } catch (e) {
      setErrors([humanMessage(e)]);
      setDeleting(false);
    }
  };
  const issueFor = (i: number) => issues.filter((x) => (x.path ?? "").startsWith(`components.${i}`)).map((x) => x.message);
  const openSettings = (id: string | null) => {
    if (id === null) return;
    snapshot();
    design(id);
  };
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (working || pickAt !== null || opened || previewing || !(e.ctrlKey || e.metaKey)) return;
      const target = e.target as HTMLElement;
      if (target.closest("input, textarea, [contenteditable=true]")) return;
      const key = e.key.toLowerCase();
      if (key === "z" && !e.shiftKey) {
        e.preventDefault();
        undo();
      } else if (key === "y" || (key === "z" && e.shiftKey)) {
        e.preventDefault();
        redo();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [working, pickAt, opened, previewing, undo, redo]);

  const itemCard = ({ c, i }: Cell, column: number) => {
    const Icon = TYPE_ICONS[c.type];
    const problemKey = problem(c);
    const bad = issueFor(i)[0] ?? (problemKey ? t(`pages.problem.${problemKey}`) : null);
    const hover = over?.kind === "item" && over.index === i ? over : null;
    return (
      <li
        key={c.id}
        className="relative min-w-0"
        onDragOver={(e) => {
          if (!dragging() || dragNew.current === "section") return;
          e.preventDefault();
          e.stopPropagation();
          const r = e.currentTarget.getBoundingClientRect();
          const after = e.clientY > r.top + r.height / 2;
          if (over?.kind !== "item" || over.index !== i || over.after !== after) setOver({ kind: "item", index: i, after });
        }}
        onDrop={(e) => {
          e.preventDefault();
          e.stopPropagation();
          dropAt(hover?.after ? i + 1 : i, column);
        }}
      >
        {hover && <span aria-hidden className={cn("pointer-events-none absolute inset-x-0 z-10 h-1 rounded bg-accent", hover.after ? "-bottom-2" : "-top-2")} />}
        <div className={cn("rounded-lg border bg-surface shadow-sm", bad ? "border-danger/60" : "border-border")}>
          <div className="flex items-center gap-1.5 border-b border-border px-2 py-1.5">
            <button
              type="button"
              draggable
              aria-label={`${t("pages.drag")}: ${c.id}`}
              title={t("pages.drag")}
              onDragStart={(e) => {
                e.dataTransfer.setData("text/plain", c.id);
                e.dataTransfer.effectAllowed = "move";
                dragFrom.current = i;
              }}
              onDragEnd={resetDrag}
              className="grid h-7 w-7 shrink-0 cursor-grab place-items-center rounded text-muted hover:bg-raised"
            >
              <GripVertical size={14} aria-hidden />
            </button>
            <Icon size={14} className="shrink-0 text-accent" aria-hidden />
            <button type="button" onClick={() => openSettings(c.id)} aria-label={`${t("pages.settings")}: ${c.title || typeName(c)}`} className="min-w-0 flex-1 truncate text-left text-sm font-semibold hover:text-accent">
              {c.title || typeName(c)}
            </button>
            {c.type !== "style" && (
              <Button variant="ghost" aria-label={`${t("pages.duplicate")}: ${c.id}`} title={t("pages.duplicate")} onClick={() => apply((all) => duplicate(all, i))}>
                <Copy size={14} aria-hidden />
              </Button>
            )}
            <Button variant="ghost" aria-label={`${t("pages.settings")}: ${c.id}`} onClick={() => openSettings(c.id)}>
              <Pencil size={14} aria-hidden />
            </Button>
            <Button variant="ghost" aria-label={`${t("pages.remove_component")}: ${c.id}`} onClick={() => apply((all) => all.filter((x) => x.id !== c.id))}>
              <Trash2 size={14} aria-hidden />
            </Button>
          </div>
          <button type="button" onClick={() => openSettings(c.id)} tabIndex={-1} aria-hidden className="block w-full space-y-2 p-3 text-left">
            <Sketch c={c} />
            <span className="block truncate text-xs text-muted">
              <span className="font-medium">{typeName(c)}</span>
              {summaryOf(c, objects, t) ? ` · ${summaryOf(c, objects, t)}` : ""}
            </span>
          </button>
          {bad && <p className="border-t border-danger/40 px-3 py-1.5 text-xs text-danger">{bad}</p>}
        </div>
      </li>
    );
  };

  const columnCell = (g: Group, k: number) => {
    const key = `${g.headerIndex}:${k}`;
    const active = over?.kind === "cell" && over.key === key;
    const items = g.columns[k] ?? [];
    return (
      <div
        key={k}
        role="group"
        aria-label={`${g.header?.title || t("pages.no_section")}: ${t("pages.column")} ${k + 1}`}
        className={cn("min-w-0 space-y-2 rounded-lg border-2 border-dashed p-2 transition-colors", active ? "border-accent bg-accent/10" : "border-border bg-raised/40")}
        onDragOver={(e) => {
          if (!dragging() || dragNew.current === "section") return;
          e.preventDefault();
          if (!active) setOver({ kind: "cell", key });
        }}
        onDragLeave={(e) => {
          if (!e.currentTarget.contains(e.relatedTarget as Node)) setOver((o) => (o?.kind === "cell" && o.key === key ? null : o));
        }}
        onDrop={(e) => {
          e.preventDefault();
          dropAt(g.end, k);
        }}
      >
        {items.length > 0 && <ul aria-label={`${t("pages.components")}: ${t("pages.column")} ${k + 1}`} className="space-y-3">{items.map((cell) => itemCard(cell, k))}</ul>}
        <button
          type="button"
          aria-label={`${t("pages.slot_add")} (${g.header?.title || t("pages.no_section")}, ${t("pages.column")} ${k + 1})`}
          onClick={() => setPickAt({ index: g.end, column: k })}
          className={cn("grid w-full place-items-center rounded-lg text-center text-xs text-muted hover:text-accent", items.length === 0 ? "min-h-28 border border-dashed border-border/70 hover:border-accent/60" : "h-9")}
        >
          <span className="flex items-center gap-1.5">
            <Plus size={14} aria-hidden />
            {items.length === 0 ? t("pages.slot_empty") : t("pages.slot_add")}
          </span>
        </button>
      </div>
    );
  };

  const [query, setQuery] = useState("");
  const [pickQuery, setPickQuery] = useState("");
  const found = (q: string) => palette.filter((p) => fold(`${p.label} ${p.hint}`).includes(fold(q.trim())));
  const [paletteEl, setPaletteEl] = useState<HTMLElement | null>(null);
  const [canvasEl, setCanvasEl] = useState<HTMLDivElement | null>(null);
  const paletteStyle = usePaletteHeight(paletteEl, canvasEl);
  const categories = CATEGORIES.map(([category, types]) => ({ category, items: types.flatMap((type) => palette.filter((p) => p.type === type)) }));

  const paletteItem = ({ key, type, label, hint, preset }: PaletteEntry) => {
    const Icon = TYPE_ICONS[type];
    return (
      <li key={key}>
        <button
          type="button"
          draggable
          aria-label={t("pages.add_type", { type: label })}
          title={`${hint}. ${t("pages.palette_hint")}`}
          onDoubleClick={() => addFromPalette(type, preset)}
          onDragStart={(e) => {
            e.dataTransfer.setData("text/plain", type);
            e.dataTransfer.effectAllowed = "copy";
            dragNew.current = type;
            dragPreset.current = preset;
          }}
          onDragEnd={resetDrag}
          className="flex w-full cursor-grab items-center gap-2.5 rounded-lg border border-border bg-surface px-2.5 py-1.5 text-left text-sm hover:border-accent/60 hover:shadow-glow"
        >
          <span className="grid h-7 w-7 shrink-0 place-items-center rounded-md bg-accent/10 text-accent">
            <Icon size={16} aria-hidden />
          </span>
          <span className="min-w-0 flex-1">
            <span className="block truncate font-medium">{label}</span>
            <span className="page-builder-hint truncate text-[11px] text-muted">{hint}</span>
          </span>
        </button>
      </li>
    );
  };

  /** Pomocnik stoi w tym samym miejscu drzewa w każdym widoku, więc rozmowa nie znika. */
  const withHelper = (view: ReactNode) => (
    <>
      {view}
      {helper}
    </>
  );

  if (designing)
    return withHelper(
      <div {...touched.props} {...locked}>
        <Page
          title={designing.title || t("pages.type.form")}
          crumbs={[
            { label: t("nav.pages_config"), to: CONFIG },
            { label: name || t("pages.new"), to: canvasUrl() },
          ]}
          actions={
            <>
              {helperButton}
              <Button variant="primary" onClick={closeDesign}>
                {t("obj.field.done")}
              </Button>
            </>
          }
        >
          <div className="space-y-4">
            <SyncNotice conflict={sync.conflict} stale={sync.stale} onLoad={() => void sync.reload()} onOverwrite={() => void overwrite()} />
            <Card title={t("pages.c.form_settings")} collapseKey="page.form.settings">
              <ComponentSettings typeName={typeName(designing)} pageId={editing ? pageId : undefined} c={designing} objects={objects} params={params} onChange={(change) => patch(designing.id, change)} />
            </Card>
            {designing.object_id && <FormDesigner key={`${sync.epoch}:${designing.id}:${designing.object_id}`} pageId={editing ? pageId : undefined} c={designing} onChange={(change) => patch(designing.id, change)} />}
          </div>
        </Page>
      </div>
    );

  if (styling)
    return withHelper(
      <div {...touched.props} {...locked}>
        <Page
          title={t("pages.type.style")}
          crumbs={[
            { label: t("nav.pages_config"), to: CONFIG },
            { label: name || t("pages.new"), to: canvasUrl() },
          ]}
          actions={
            <>
              {helperButton}
              <Button variant="primary" onClick={closeDesign}>
                {t("obj.field.done")}
              </Button>
            </>
          }
        >
          <div className="space-y-4">
            <SyncNotice conflict={sync.conflict} stale={sync.stale} onLoad={() => void sync.reload()} onOverwrite={() => void overwrite()} />
            <StyleDesigner c={styling} components={components} history={styleSteps} onHistory={setStyleSteps} onChange={(change) => patch(styling.id, change)} />
          </div>
        </Page>
      </div>
    );

  if (siting || plain || previewing)
    return withHelper(
      <div {...touched.props} {...locked}>
        <Page
          title={opened ? opened.title || typeName(opened) : t("pages.site.preview")}
          crumbs={[
            { label: t("nav.pages_config"), to: CONFIG },
            { label: name || t("pages.new"), to: canvasUrl() },
          ]}
          actions={
            <>
              {helperButton}
              <Button variant="primary" onClick={closeDesign}>
                {t("obj.field.done")}
              </Button>
            </>
          }
        >
          <div className="space-y-4">
            <SyncNotice conflict={sync.conflict} stale={sync.stale} onLoad={() => void sync.reload()} onOverwrite={() => void overwrite()} />
            {siting ? (
              <SiteSettings pageId={editing ? pageId : undefined} c={siting} components={components} onChange={(change) => patch(siting.id, change)} onSection={patch} preview={<PageBody components={[siting]} pageId="preview" site {...PREVIEW} />} />
            ) : plain ? (
              // nazwa rodzaju stoi w tytule ekranu, dopóki komponent nie ma własnego tytułu
              <Card title={plain.title ? typeName(plain) : t("pages.settings")} collapseKey="page.component.settings">
                <ComponentSettings typeName={typeName(plain)} pageId={editing ? pageId : undefined} c={plain} objects={objects} params={params} onChange={(change) => patch(plain.id, change)} />
              </Card>
            ) : (
              <DevicePreview components={components} />
            )}
          </div>
        </Page>
      </div>
    );

  return withHelper(
    <>
      <div {...touched.props}>
      <FormPage
        sections
        title={editing ? name || "…" : t("pages.new")}
        audit={audit ?? undefined}
        crumbs={[{ label: t("nav.pages_config"), to: CONFIG }]}
        cancelTo={back}
        auto={editing ? auto : undefined}
        submitLabel={editing ? undefined : t("agent.create")}
        onSubmit={submit}
        busy={busy}
        errors={errors}
        extraActions={
          <>
            {helperButton}
            <Button variant="ghost" onClick={openPreview}>
              <Eye size={14} aria-hidden />
              {t("pages.site.preview")}
            </Button>
            {editing && !working ? (
            <>
              <PresenceMark kind="page" id={pageId} />
              {audit && <VersionActions apiBase={`/pages/${pageId}`} uiBase={`${CONFIG}/${pageId}`} state={audit} onChanged={() => window.location.reload()} />}
              <LinkButton to={`${CONFIG}/${pageId}/share`} variant="ghost">
                <Users size={14} aria-hidden />
                {t("pages.share")}
              </LinkButton>
              <PageServiceLink pageId={pageId} />
              <a href={`/api/pages/${pageId}/export`} download={`${name || "strona"}.json`} className="inline-flex items-center justify-center gap-2 rounded-md px-3 py-1.5 text-sm font-medium text-muted hover:bg-raised hover:text-text">
                {t("pages.export")}
              </a>
              <Button variant="ghost" aria-label={t("pages.delete")} onClick={() => setDeleting(true)}>
                <Trash2 size={14} aria-hidden />
              </Button>
            </>
            ) : null}
          </>
        }
      >
        <div {...locked} className="space-y-4">
        <SyncNotice conflict={sync.conflict} stale={sync.stale} onLoad={() => void sync.reload()} onOverwrite={() => void overwrite()} />
        {audit && <VersionStatus state={audit} />}
        <Card title={t("pages.section.basics")} collapseKey="page.basics">
          <div className="grid gap-3 sm:grid-cols-2">
            <InputField label={t("pages.name")} translateRef={editing ? `page:${pageId}:name` : undefined} value={name} onChange={setName} required />
            <InputField label={t("pages.description")} translateRef={editing ? `page:${pageId}:description` : undefined} value={description} onChange={setDescription} />
          </div>
          {editing && <IconField owner={{ kind: "page", id: pageId }} fallback={<TileIcon icon={LayoutDashboard} />} />}
        </Card>
        <Card title={t("pages.section.layout")} collapseKey="page.layout">
        <div className="page-builder">
          <div className="page-builder-grid">
          <div ref={setCanvasEl} role="group" aria-label={t("pages.canvas")} className="min-w-0 flex-1 space-y-4">
            {groups.map((g) => (
              <Fragment key={g.headerIndex}>
              <section
                aria-label={g.header?.title || t("pages.no_section")}
                className="relative rounded-xl border border-border bg-surface shadow-sm"
                onDragOver={(e) => {
                  // sekcja z palety albo przenoszona sekcja: wstawienie przed lub za tę sekcję wg połowy wysokości
                  if (dragNew.current !== "section" && dragGroup.current === null) return;
                  if (dragGroup.current === g.headerIndex) return;
                  e.preventDefault();
                  const r = e.currentTarget.getBoundingClientRect();
                  const after = e.clientY > r.top + r.height / 2;
                  if (over?.kind !== "group" || over.index !== g.headerIndex || over.after !== after) setOver({ kind: "group", index: g.headerIndex, after });
                }}
                onDragLeave={(e) => {
                  if (!e.currentTarget.contains(e.relatedTarget as Node)) setOver((o) => (o?.kind === "group" && o.index === g.headerIndex ? null : o));
                }}
                onDrop={(e) => {
                  if (dragNew.current !== "section" && dragGroup.current === null) return;
                  e.preventDefault();
                  const r = e.currentTarget.getBoundingClientRect();
                  const after = e.clientY > r.top + r.height / 2;
                  const fresh = dragNew.current === "section";
                  const from = groups.find((x) => x.headerIndex === dragGroup.current);
                  resetDrag();
                  if (!after && g.headerIndex < 0) {
                    // przed komponentami bez sekcji z początku strony: zostają bez sekcji za wstawioną sekcją
                    const made = fresh ? newComponent("section", components) : null;
                    if (!made && !from) return;
                    apply((all) => beforeLeading(all, plainMarker([...all, ...(made ? [made] : [])], newComponent), made ? [made] : [], from ?? null));
                    if (made) design(made.id);
                    return;
                  }
                  if (fresh) return insertAt(after ? g.end : g.headerIndex, 0, "section");
                  if (from) apply((all) => moveGroup(all, from, after ? (g.end < all.length ? g.end : null) : g.headerIndex));
                }}
              >
                {over?.kind === "group" && over.index === g.headerIndex && (
                  <span aria-hidden className={cn("pointer-events-none absolute inset-x-0 z-10 h-1 rounded bg-accent", over.after ? "-bottom-2.5" : "-top-2.5")} />
                )}
                <div className="flex items-center gap-2 rounded-t-xl border-b border-border bg-raised px-3 py-2">
                  {g.header ? (
                    <button
                      type="button"
                      draggable
                      aria-label={`${t("pages.drag_section")}: ${g.header.title}`}
                      title={t("pages.drag_section")}
                      onDragStart={(e) => {
                        e.dataTransfer.setData("text/plain", g.header?.id ?? "");
                        e.dataTransfer.effectAllowed = "move";
                        dragGroup.current = g.headerIndex;
                      }}
                      onDragEnd={resetDrag}
                      className="grid h-7 w-7 shrink-0 cursor-grab place-items-center rounded text-muted hover:bg-border/40"
                    >
                      <GripVertical size={14} aria-hidden />
                    </button>
                  ) : null}
                  <Columns3 size={16} className="shrink-0 text-accent" aria-hidden />
                  {g.header ? (
                    <>
                      <button type="button" onClick={() => openSettings(g.header?.id ?? null)} aria-label={`${t("pages.settings")}: ${g.header.title}`} className="min-w-0 flex-1 truncate text-left text-sm font-semibold hover:text-accent">
                        {g.header.title}
                      </button>
                      <div className="flex shrink-0 items-center gap-0.5 text-xs text-muted">
                        <button type="button" disabled={g.cols <= 1} onClick={() => setColumns(g, g.cols - 1)} aria-label={`${t("obj.section.remove_column")}: ${g.header.title}`} title={t("obj.section.remove_column")} className="grid h-6 w-6 place-items-center rounded hover:bg-surface hover:text-text disabled:opacity-30">
                          <Minus size={12} aria-hidden />
                        </button>
                        <span className="min-w-16 text-center">{t("pages.c.columns_layout", { n: g.cols })}</span>
                        <button type="button" disabled={g.cols >= 4} onClick={() => setColumns(g, g.cols + 1)} aria-label={`${t("obj.section.add_column")}: ${g.header.title}`} title={t("obj.section.add_column")} className="grid h-6 w-6 place-items-center rounded hover:bg-surface hover:text-text disabled:opacity-30">
                          <Plus size={12} aria-hidden />
                        </button>
                      </div>
                      <Button variant="ghost" aria-label={`${t("pages.settings")}: ${g.header.id}`} onClick={() => openSettings(g.header?.id ?? null)}>
                        <Pencil size={14} aria-hidden />
                      </Button>
                      <Button variant="ghost" aria-label={`${t("pages.remove_component")}: ${g.header.id}`} onClick={() => apply((all) => all.filter((x) => x.id !== g.header?.id))}>
                        <Trash2 size={14} aria-hidden />
                      </Button>
                    </>
                  ) : (
                    <span className="min-w-0 flex-1 truncate text-sm text-muted">{t("pages.no_section")}</span>
                  )}
                </div>
                <div className={cn("grid gap-3 p-3", COLUMNS_CLASS[g.cols])}>{Array.from({ length: g.cols }, (_, k) => columnCell(g, k))}</div>
              </section>
              </Fragment>
            ))}
            {groups.length === 0 && (
              <div
                aria-label={t("pages.canvas_empty")}
                onDragOver={(e) => {
                  if (!dragging()) return;
                  e.preventDefault();
                  setOver({ kind: "section" });
                }}
                onDragLeave={() => setOver(null)}
                onDrop={(e) => {
                  e.preventDefault();
                  const fresh = dragNew.current;
                  resetDrag();
                  if (fresh) insertAt(0, 0, fresh, dragPreset.current);
                }}
                className={cn("grid min-h-48 w-full place-items-center rounded-xl border-2 border-dashed text-sm", over?.kind === "section" ? "border-accent bg-accent/10 text-accent" : "border-border text-muted")}
              >
                {t("pages.canvas_empty")}
              </div>
            )}
          </div>
          <aside ref={setPaletteEl} style={paletteStyle} aria-label={t("pages.palette")} className="page-builder-palette space-y-1.5">
            <div className="page-builder-head space-y-1.5">
              <div className="flex items-center justify-between">
              <p className="text-xs font-semibold uppercase tracking-wide text-muted">{t("pages.palette")}</p>
              <span className="flex gap-0.5">
                <Button variant="ghost" aria-label={t("pages.undo")} title={`${t("pages.undo")} (Ctrl+Z)`} disabled={past.length === 0} onClick={undo}>
                  <Undo2 size={14} aria-hidden />
                </Button>
                <Button variant="ghost" aria-label={t("pages.redo")} title={`${t("pages.redo")} (Ctrl+Y)`} disabled={future.length === 0} onClick={redo}>
                  <Redo2 size={14} aria-hidden />
                </Button>
              </span>
              </div>
              <PaletteSearch value={query} onChange={setQuery} />
            </div>
            {query.trim() ? (
              <>
                <ul className="page-builder-types gap-1.5">{found(query).map(paletteItem)}</ul>
                {found(query).length === 0 && <p className="text-xs text-muted">{t("pages.palette_none")}</p>}
              </>
            ) : (
              categories.map(({ category, items }) => (
                <Card key={category} title={t(`pages.cat.${category}`)} collapseKey={`page.palette.${category}`} flush>
                  <ul className="page-builder-types gap-1.5 p-1.5">{items.map(paletteItem)}</ul>
                </Card>
              ))
            )}
            {objects.length === 0 && <p className="text-xs text-muted">{t("pages.no_objects")}</p>}
          </aside>
          </div>
        </div>
        </Card>
        </div>
      </FormPage>
      </div>
      {pickAt !== null && (
        <Modal open onOpenChange={(o) => !o && (setPickAt(null), setPickQuery(""))} title={t("pages.pick_component")}>
          <div className="space-y-3">
            <PaletteSearch value={pickQuery} onChange={setPickQuery} focus />
            {found(pickQuery).every(({ type }) => type === "section") && <p className="text-sm text-muted">{t("pages.palette_none")}</p>}
            {categories.map(({ category, items }) => {
              const matching = new Set(found(pickQuery).map((p) => p.key));
              const shown = items.filter(({ type, key }) => type !== "section" && matching.has(key));
              if (shown.length === 0) return null;
              return (
                <section key={category} aria-label={t(`pages.cat.${category}`)} className="space-y-1.5">
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-muted">{t(`pages.cat.${category}`)}</h3>
                  <ul className="grid gap-2 sm:grid-cols-2">
                    {shown.map(({ key, type, label, hint, preset }) => {
                      const Icon = TYPE_ICONS[type];
                      return (
                        <li key={key}>
                          <button
                            type="button"
                            onClick={() => {
                              const at = pickAt;
                              setPickAt(null);
                              setPickQuery("");
                              insertAt(at.index, at.column, type, preset);
                            }}
                            className="flex w-full items-center gap-2.5 rounded-lg border border-border bg-surface px-3 py-2 text-left text-sm hover:border-accent/60"
                          >
                            <span className="grid h-7 w-7 shrink-0 place-items-center rounded-md bg-accent/10 text-accent">
                              <Icon size={16} aria-hidden />
                            </span>
                            <span className="min-w-0 flex-1">
                              <span className="block truncate font-medium">{label}</span>
                              <span className="block truncate text-[11px] text-muted">{hint}</span>
                            </span>
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                </section>
              );
            })}
          </div>
        </Modal>
      )}
      <ConfirmDialog open={deleting} onOpenChange={setDeleting} title={t("pages.delete_title")} message={t("pages.delete_confirm", { name })} confirmLabel={t("common.delete")} onConfirm={remove} />
    </>
  );
}
