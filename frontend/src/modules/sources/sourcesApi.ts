// SPDX-License-Identifier: LicenseRef-ABPM
/** Typy API indeksu wiedzy (moduł backendu `sources`) i konfiguracji źródła. */

export const INDEXED_KINDS = ["text", "dir", "url"];

export interface CategoryValue {
  value: string;
  /** wskazówka dla AI, co należy do kategorii */
  description?: string;
  heading?: string[];
  title?: string[];
  labels?: string[];
  text?: string[];
  hidden?: boolean;
}

export interface CategoryDimension {
  key: string;
  label: string;
  level: "document" | "section";
  /** treść może należeć do wielu wartości naraz */
  multi?: boolean;
  values: CategoryValue[];
}

/** wymiar z kategoriami dodanymi przez użytkownika */
export const OWN_CATEGORIES = "category";

/** wartość kategorii: jedna albo wiele */
export type Categories = Record<string, string | string[]>;

export const categoryNames = (categories: Categories): string[] => Object.values(categories).flat();

export interface CategoryFacet {
  key: string;
  label: string;
  value: string;
  count: number;
}

export interface KnowledgeConfig {
  check_minutes: number;
  audience: { users: string[]; roles: string[] };
  flavor: "" | "cloud" | "datacenter";
  mcp_server_id: string;
  mcp_tools: string[];
  recipe: Record<string, unknown> | null;
  include_restricted: boolean;
  categories: CategoryDimension[];
}

export const DEFAULT_CONFIG: KnowledgeConfig = {
  check_minutes: 60,
  audience: { users: [], roles: [] },
  flavor: "",
  mcp_server_id: "",
  mcp_tools: [],
  recipe: null,
  include_restricted: false,
  categories: [],
};

export interface KnowledgeOptions {
  users: { id: string; name: string }[];
  roles: string[];
  templates: { key: string; label: string; dimensions: CategoryDimension[] }[];
}

export interface McpServerInfo {
  id: string;
  name: string;
  tools: { name: string; description?: string; read_only?: boolean }[];
}

export type ItemStatus = "pending" | "ok" | "error" | "restricted" | "gone";

export interface SourceItem {
  id: string;
  ref: string;
  include_children: boolean;
  implicit: boolean;
  title: string;
  status: ItemStatus;
  error: string;
  documents: number;
  remote_updated_at: string | null;
  remote_author: string;
  checked_at: string | null;
}

export interface IndexOverview {
  supported: boolean;
  accepts_links: boolean;
  browsable?: boolean;
  /** adres całego systemu (MCP, Confluence): elementy mają podrzędne */
  hierarchical?: boolean;
  /** źródło samo wykrywa zmiany i się odświeża */
  automatic?: boolean;
  items: SourceItem[];
  documents: number;
  chunks: number;
  vectors: number;
  embedding_error: string | null;
  /** dokumenty czekające na kategorie */
  unclassified?: number;
}

export interface BrowseNode {
  ref: string;
  title: string;
  kind: "space" | "folder" | "page" | "file";
  selectable: boolean;
  expandable: boolean;
  added: boolean;
}

export interface DocumentRow {
  id: string;
  title: string;
  url: string;
  /** pełna ścieżka pliku, adres albo identyfikator u źródła */
  location?: string;
  updated_at: string | null;
  categories: Categories;
}

export interface DocumentSection {
  id: string;
  ordinal: number;
  heading_path: string[];
  text: string;
  categories: Categories;
  manual: boolean;
}

export interface DocumentDetail extends DocumentRow {
  sections: DocumentSection[];
}

export interface SearchHit {
  document_id: string;
  title: string;
  heading: string;
  url: string;
  text: string;
  categories: Categories;
}

export interface RecipeResult {
  recipe: Record<string, unknown>;
  sample: { title: string; text: string };
}

export const when = (iso: string | null | undefined): string => {
  if (!iso) return "";
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? iso : date.toLocaleString("pl-PL", { dateStyle: "short", timeStyle: "short" });
};

/** Odnośnik tylko dla adresów http(s): adres pochodzi z zewnętrznej treści. */
export const safeUrl = (url: string): string | null => (/^https?:\/\//i.test(url) ? url : null);
