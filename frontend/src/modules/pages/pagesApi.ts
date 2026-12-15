// SPDX-License-Identifier: LicenseRef-ABPM
import type { AuditInfo, FilterGroup, VersionState } from "@/modules/design_system";
export type ComponentType = "table" | "kpi" | "chart" | "record" | "filter" | "markdown" | "section" | "image";
export const COMPONENT_TYPES: ComponentType[] = ["section", "filter", "kpi", "chart", "table", "record", "markdown", "image"];
export const METRICS = ["count", "sum", "avg", "min", "max"] as const;
export type Metric = (typeof METRICS)[number];
export const CHARTS = ["bar", "line", "pie"] as const;
export type ChartKind = (typeof CHARTS)[number];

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
  param: string;
  key_field: string;
  related: Related[];
  text: string;
  /** grafika: zdjęcie z biblioteki, kadr (ułamki oryginału) i szerokość w px (0 = pełna) */
  image_id: string;
  crop: { x: number; y: number; w: number; h: number } | null;
  width: number;
}
export interface PageSpec {
  name: string;
  description: string;
  components: Component[];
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

export const newComponent = (type: ComponentType, existing: Component[]): Component => {
  let n = existing.length + 1;
  while (existing.some((c) => c.id === `${type}_${n}`)) n += 1;
  return { id: `${type}_${n}`, type, title: type === "section" ? "Sekcja" : "", size: "full", column: 0, layout_columns: 2, object_id: null, filters: { op: "and", items: [] }, columns: [], sort: "", desc: false, limit: 20, paginate: false, metric: "count", field: "", group_by: "", by_month: false, chart: "bar", param: "", key_field: "", related: [], text: "", image_id: "", crop: null, width: 0 };
};

/** Komponent gotowy do zapisu: wymagane odwołania są uzupełnione (serwer sprawdza resztę). */
export function problem(c: Component): string | null {
  if (c.type === "section") return c.title.trim() ? null : "title";
  if (c.type === "markdown") return c.text.trim() ? null : "text";
  if (c.type === "image") return c.image_id ? null : "image";
  if (!c.object_id) return "object";
  if ((c.type === "kpi" || c.type === "chart") && c.metric !== "count" && !c.field) return "field";
  if (c.type === "chart" && !c.group_by) return "group_by";
  if (c.type === "filter" && (!c.param || !c.field)) return "param";
  if (c.type === "record" && (!c.param || !c.key_field)) return "key_field";
  return null;
}

export const movedTo = <T,>(list: T[], from: number, to: number): T[] => {
  if (from === to || from < 0 || to < 0 || from >= list.length || to >= list.length) return list;
  const next = [...list];
  const [item] = next.splice(from, 1);
  if (item !== undefined) next.splice(to, 0, item);
  return next;
};
