// SPDX-License-Identifier: LicenseRef-ABPM
import type { AuditInfo, FilterGroup, VersionState } from "@/modules/design_system";
export type ComponentType = "table" | "kpi" | "chart" | "record" | "filter" | "markdown" | "section" | "image" | "clock" | "timeline" | "chat" | "form" | "button" | "gallery" | "calendar" | "kanban" | "style" | "navbar" | "hero" | "cards" | "faq" | "footer" | "addon";
/** typy z palety; klocki dodatków (`addon`) dochodzą z `/pages/addon-blocks` */
export const COMPONENT_TYPES: ComponentType[] = ["section", "filter", "kpi", "chart", "table", "record", "gallery", "calendar", "kanban", "form", "button", "timeline", "chat", "markdown", "image", "clock", "navbar", "hero", "cards", "faq", "footer", "style"];
/** klocki wizytówki: sama treść autora w `items`, bez obiektu */
export const SITE_TYPES: ComponentType[] = ["navbar", "hero", "cards", "faq", "footer"];
/** strona z menu, banerem albo stopką wygląda dla oglądającego jak zwykła strona WWW */
export const isSite = (components: { type: ComponentType }[]) => components.some((c) => c.type === "navbar" || c.type === "hero" || c.type === "footer");
export const PAGE_LINK = "page:";
export type Background = "none" | "soft" | "accent" | "dark" | "gradient" | "image";
export interface SiteItem {
  id: string;
  title: string;
  text: string;
  badge: string;
  value: string;
  unit: string;
  image_id: string;
  link: string;
  link_label: string;
  group: string;
  primary: boolean;
  points: string[];
}
export const newItem = (items: SiteItem[]): SiteItem => {
  let n = items.length + 1;
  while (items.some((i) => i.id === `i${n}`)) n += 1;
  return { id: `i${n}`, title: "", text: "", badge: "", value: "", unit: "", image_id: "", link: "", link_label: "", group: "", primary: false, points: [] };
};
export const FORM_MODES = ["create", "edit"] as const;
export type FormMode = (typeof FORM_MODES)[number];
export const METRICS = ["count", "sum", "avg", "min", "max"] as const;
export type Metric = (typeof METRICS)[number];
export const CHARTS = ["column", "bar", "line", "area", "pie", "donut"] as const;
export type ChartKind = (typeof CHARTS)[number];
export const DATE_UNITS = ["none", "day", "week", "month", "quarter", "year"] as const;
export type DateUnit = (typeof DATE_UNITS)[number];
export const CHART_ORDERS = ["auto", "label_asc", "label_desc", "value_desc", "value_asc"] as const;
export type ChartOrder = (typeof CHART_ORDERS)[number];
export const STACKS = ["none", "stacked", "percent"] as const;
export type ChartStack = (typeof STACKS)[number];
export const LEGENDS = ["auto", "bottom", "right", "none"] as const;
export type ChartLegend = (typeof LEGENDS)[number];
export const PALETTES = ["default", "cool", "warm", "mono"] as const;
export type Palette = (typeof PALETTES)[number];
export const NUMBER_FORMATS = ["auto", "integer", "decimal", "compact", "percent"] as const;
export type NumberFormat = (typeof NUMBER_FORMATS)[number];
export const CLOCK_STYLES = ["digital", "analog", "text"] as const;
export type ClockStyle = (typeof CLOCK_STYLES)[number];
export const TIMELINE_SCALES = ["auto", "day", "week", "month", "quarter", "year"] as const;
export type TimelineScale = (typeof TIMELINE_SCALES)[number];
export const ORIENTATIONS = ["horizontal", "vertical"] as const;
export type Orientation = (typeof ORIENTATIONS)[number];
/** pole w boxie rekordu na osi czasu: własna etykieta (pusta = etykieta pola) i czy ją pokazać */
export interface BoxField {
  key: string;
  label: string;
  show_label: boolean;
}
/** rodzaje wykresu, które dzielą grupy na serie (koło nie) */
export const SERIES_CHARTS: ChartKind[] = ["column", "bar", "line", "area"];

export interface FilterSpec {
  field: string;
  op: string;
  value: string;
  /** 0 albo brak = osobny warunek (I), ta sama liczba > 0 = grupa LUB */
  group?: number;
}
export interface Related {
  title: string;
  object_id: string;
  match_field: string;
  source_field: string;
  columns: string[];
  limit: number;
  result_field?: string;
  run_field?: string;
  retry_field?: string;
  retry_value?: string;
}
export interface FormItemCfg {
  key: string;
  /** pusta = etykieta pola obiektu */
  label: string;
  help: string;
}
export interface FormSectionCfg {
  title: string;
  columns: 1 | 2 | 3 | 4;
  halign: "left" | "center" | "right";
  valign: "top" | "middle" | "bottom";
  images: { image_id: string; crop?: { x: number; y: number; w: number; h: number } | null; width?: number; alt?: string }[];
  fields: FormItemCfg[];
}
/** parametr strony z id rekordu, z którym ją otwarto (wiersz tabeli, box osi czasu, przycisk) */
export const RECORD_PARAM = "_record";
/** zalogowany gość (strona „Gość z kodem”): jego id w katalogu gości i adres, wstawia je serwer */
export const GUEST_PARAM = "_guest";
export const GUEST_EMAIL_PARAM = "_guest_email";
/** termin wybrany w kalendarzu, przekazywany formularzowi na tej albo wskazanej stronie */
export const START_PARAM = "_start";
export const END_PARAM = "_end";
export const GALLERY_VIEWS = ["grid", "rows", "slides"] as const;
export type GalleryView = (typeof GALLERY_VIEWS)[number];
export const CALENDAR_VIEWS = ["week", "day"] as const;
export type CalendarViewKind = (typeof CALENDAR_VIEWS)[number];
export const SLOT_MINUTES = [15, 30, 45, 60, 90, 120] as const;
export interface Prefill {
  field: string;
  param: string;
}
export const BUTTON_ACTIONS = ["page", "url", "process"] as const;
export type ButtonAction = (typeof BUTTON_ACTIONS)[number];
/** komponenty, które mogą otwierać inną stronę */
export const LINKING: ComponentType[] = ["button", "table", "timeline", "record", "kpi", "gallery", "calendar", "kanban"];
export interface ProcessInput {
  key: string;
  param: string;
}

export interface Component {
  id: string;
  type: ComponentType;
  title: string;
  /** pole historyczne (ignorowane): komponent zawsze wypełnia jedną kolumnę swojej sekcji */
  size: "full" | "half";
  /** kolumna sekcji (od 0), w której stoi komponent */
  column: number;
  /** sekcja: liczba kolumn kolejnych komponentów (1 do 4) */
  layout_columns: number;
  object_id: string | null;
  /** wyrażenie filtra (drzewo grup I/LUB) */
  filters: FilterGroup;
  columns: string[];
  sort: string;
  desc: boolean;
  limit: number;
  /** tabela: stronicowanie po `limit` wierszy */
  paginate: boolean;
  metric: Metric;
  field: string;
  group_by: string;
  by_month: boolean;
  chart: ChartKind;
  /** wykres: drugie pole grupujące (serie), stos, grupowanie dat, kolejność, top N i „Inne” */
  series_by: string;
  stack: ChartStack;
  date_unit: DateUnit;
  order: ChartOrder;
  top: number;
  others: boolean;
  skip_empty: boolean;
  cumulative: boolean;
  /** wykres: wygląd */
  palette: Palette;
  legend: ChartLegend;
  show_values: boolean;
  grid: boolean;
  x_title: string;
  y_title: string;
  target: number | null;
  target_label: string;
  /** karta wartości i wykres: format liczb */
  number_format: NumberFormat;
  prefix: string;
  suffix: string;
  /** zegar */
  clock_style: ClockStyle;
  timezone: string;
  hour12: boolean;
  seconds: boolean;
  show_date: boolean;
  /** oś czasu: pola dat, kolor według pola, zakres, kierunek, wskaźnik „teraz”, pola boxa i szczegółów */
  start_field: string;
  end_field: string;
  color_field: string;
  scale: TimelineScale;
  orientation: Orientation;
  show_now: boolean;
  box: BoxField[];
  detail_columns: string[];
  /** rekord, formularz, szczegóły osi czasu: nazwany układ rekordu obiektu (pusty = domyślny, gdy nie wybrano pól) */
  layout: string;
  /** chat z agentem: agent, powitanie, wysokość okna w px i lista wcześniejszych rozmów */
  agent_id: string;
  greeting: string;
  height: number;
  show_history: boolean;
  /** klocek dodatku: dodatek, nazwa klocka i wskazany element */
  addon_id?: string;
  block?: string;
  item_id?: string;
  /** formularz: nowy rekord albo edycja, napis na przycisku i komunikat po zapisie */
  form_mode: FormMode;
  submit_label: string;
  success_text: string;
  /** formularz: własny układ pól, pusty = układ z obiektu */
  sections?: FormSectionCfg[];
  param: string;
  key_field: string;
  related: Related[];
  text: string;
  /** grafika: zdjęcie z biblioteki, kadr (ułamki oryginału) i szerokość w px (0 = pełna) */
  image_id: string;
  crop: { x: number; y: number; w: number; h: number } | null;
  width: number;
  /** strona otwierana kliknięciem (przycisk, tabela, oś czasu, karta rekordu i wartości) */
  open_page_id?: string;
  /** przycisk */
  action?: ButtonAction;
  url?: string;
  new_tab?: boolean;
  pass_params?: boolean;
  process_id?: string;
  process_inputs?: ProcessInput[];
  /** formularz: pola wypełniane ze strony */
  prefill?: Prefill[];
  /** galeria i kanban: pole tytułu kafelka */
  title_field?: string;
  /** galeria: zdjęcie albo film, układ i co ile sekund zmienia się slajd */
  media_field?: string;
  gallery_view?: GalleryView;
  autoplay?: number;
  /** kalendarz */
  calendar_view?: CalendarViewKind;
  day_from?: number;
  day_to?: number;
  slot_minutes?: number;
  weekdays?: "workdays" | "all";
  bookable?: boolean;
  /** kanban: karty można przenosić */
  movable?: boolean;
  /** „style” (tylko w edytorze): CSS strony i dziedziczenie po stronie nadrzędnej */
  css?: string;
  style_inherit?: boolean;
  /** klocki wizytówki */
  items?: SiteItem[];
  eyebrow?: string;
  accent?: string;
  note?: string;
  points?: string[];
  /** sekcja (i baner: `align`) */
  background?: Background;
  spacing?: "s" | "m" | "l";
  align?: "left" | "center";
  content_width?: "normal" | "narrow" | "full";
  anchor?: string;
  hide_title?: boolean;
}
export interface PageSpec {
  name: string;
  description: string;
  parent_id?: string | null;
  in_menu?: boolean;
  components: Component[];
}
export interface PageNav {
  crumbs: { id: string; name: string }[];
  menu: { id: string; name: string; current: boolean }[];
  /** strony otwierane przez komponenty, które oglądający może zobaczyć: id → nazwa */
  targets: Record<string, string>;
}
export interface PageSummary extends AuditInfo, VersionState {
  id: string;
  name: string;
  description: string;
  folder_id?: string | null;
  version: number;
  component_count: number;
}
export interface PageDetail extends PageSpec, AuditInfo, VersionState {
  id: string;
  folder_id?: string | null;
  version: number;
  can_edit: boolean;
}

export const CHART_DEFAULTS = { series_by: "", stack: "none", date_unit: "none", order: "auto", top: 0, others: false, skip_empty: false, cumulative: false, palette: "default", legend: "auto", show_values: false, grid: true, x_title: "", y_title: "", target: null, target_label: "", number_format: "auto", prefix: "", suffix: "" } satisfies Partial<Component>;
export const CLOCK_DEFAULTS = { clock_style: "digital", timezone: "", hour12: false, seconds: true, show_date: true } satisfies Partial<Component>;

export const TIMELINE_DEFAULTS = { start_field: "", end_field: "", color_field: "", scale: "auto", orientation: "horizontal", show_now: true, box: [], detail_columns: [] } satisfies Partial<Component>;
export const EMBED_DEFAULTS = { layout: "", agent_id: "", greeting: "", height: 480, show_history: true, form_mode: "create", submit_label: "", success_text: "", sections: [] } satisfies Partial<Component>;

export const BUTTON_DEFAULTS = { open_page_id: "", action: "page", url: "", new_tab: true, pass_params: true, process_id: "", process_inputs: [] } satisfies Partial<Component>;

export const APP_DEFAULTS = { prefill: [], title_field: "", media_field: "", gallery_view: "grid", autoplay: 0, calendar_view: "week", day_from: 8, day_to: 18, slot_minutes: 30, weekdays: "workdays", bookable: true, movable: true } satisfies Partial<Component>;

/** Tylko pełne adresy http i https (tę samą regułę ma serwer). */
export function webUrl(value: string): boolean {
  const odd = [...value].some((ch) => ch <= " " || ch === "\\");
  if (!value || value.length > 2000 || odd || !/^https?:\/\/[^/]/i.test(value)) return false;
  try {
    return ["http:", "https:"].includes(new URL(value).protocol);
  } catch {
    return false;
  }
}

/** Adres strony z jej parametrami (filtry i rekord z linku). */
export function pagePath(pageId: string, params: Record<string, string>): string {
  const used = Object.fromEntries(Object.entries(params).filter(([, v]) => v));
  return `/pages/${pageId}${Object.keys(used).length ? `?params=${encodeURIComponent(JSON.stringify(used))}` : ""}`;
}

export const newComponent = (type: ComponentType, existing: Component[]): Component => {
  let n = existing.length + 1;
  while (existing.some((c) => c.id === `${type}_${n}`)) n += 1;
  return { id: `${type}_${n}`, type, title: type === "section" ? "Sekcja" : "", size: "full", column: 0, layout_columns: 2, object_id: null, filters: { op: "and", items: [] }, columns: [], sort: "", desc: false, limit: 20, paginate: false, metric: "count", field: "", group_by: "", by_month: false, chart: "bar", ...CHART_DEFAULTS, ...CLOCK_DEFAULTS, ...TIMELINE_DEFAULTS, ...EMBED_DEFAULTS, ...BUTTON_DEFAULTS, ...APP_DEFAULTS, ...(type === "timeline" ? { limit: 100 } : {}), param: "", key_field: "", related: [], text: "", image_id: "", crop: null, width: 0, css: "", style_inherit: true, ...(SITE_TYPES.includes(type) ? { items: [], ...(type === "cards" ? { layout_columns: 3 } : {}) } : {}) };
};

/** Komponent gotowy do zapisu: wymagane odwołania są uzupełnione (serwer sprawdza resztę). */
export function problem(c: Component): string | null {
  if (c.type === "section") return c.title.trim() ? null : "title";
  if (c.type === "markdown") return c.text.trim() ? null : "text";
  if (c.type === "image") return c.image_id ? null : "image";
  if (c.type === "clock" || c.type === "style" || SITE_TYPES.includes(c.type)) return null;
  if (c.type === "chat") return c.agent_id ? null : "agent";
  if (c.type === "addon") return c.item_id ? null : "addon";
  if (c.type === "button") {
    if (c.action === "url") return webUrl(c.url ?? "") ? null : "url";
    if (c.action === "process") return c.process_id ? null : "process";
    return c.open_page_id ? null : "page";
  }
  if (!c.object_id) return "object";
  if ((c.type === "kpi" || c.type === "chart") && c.metric !== "count" && !c.field) return "field";
  if (c.type === "chart" && !c.group_by) return "group_by";
  if (c.type === "chart" && c.series_by && c.series_by === c.group_by) return "series_by";
  if (c.type === "filter" && (!c.param || !c.field)) return "param";
  if (c.type === "record" && c.param !== RECORD_PARAM && (!c.param || !c.key_field)) return "key_field";
  if (c.type === "form" && c.form_mode === "edit" && c.param !== RECORD_PARAM && !!c.param !== !!c.key_field) return "key_field";
  if (c.type === "kanban" && !c.group_by) return "status_field";
  if ((c.type === "timeline" || c.type === "calendar") && !c.start_field) return "start_field";
  if ((c.type === "timeline" || c.type === "calendar") && c.end_field && c.end_field === c.start_field) return "end_field";
  if (c.type === "calendar" && (c.day_to ?? 18) <= (c.day_from ?? 8)) return "hours";
  return null;
}

export const movedTo = <T,>(list: T[], from: number, to: number): T[] => {
  if (from === to || from < 0 || to < 0 || from >= list.length || to >= list.length) return list;
  const next = [...list];
  const [item] = next.splice(from, 1);
  if (item !== undefined) next.splice(to, 0, item);
  return next;
};
