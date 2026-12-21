// SPDX-License-Identifier: LicenseRef-ABPM
/** Typy API indeksu wiedzy (moduł backendu `sources`) i konfiguracji źródła. */

export const INDEXED_KINDS = ["text", "dir", "url", "files"];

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
  audience: { users: string[]; roles: string[]; groups?: string[] };
  mcp_server_id: string;
  mcp_tools: string[];
  recipe: Record<string, unknown> | null;
  categories: CategoryDimension[];
  /** katalog: agent może zmieniać w nim pliki */
  writable?: boolean;
  /** pliki: największy plik w MB */
  max_file_mb?: number;
  /** pliki: przyjmowane rodzaje */
  file_types?: FileGroup[];
}

export type FileGroup = "pdf" | "docx" | "doc" | "image" | "text";
export const FILE_GROUPS: FileGroup[] = ["pdf", "docx", "doc", "image", "text"];

/** plik wgrany do źródła wiedzy rodzaju „Pliki” */
export interface KnowledgeFile {
  id: string;
  name: string;
  kind: string;
  group: FileGroup | "";
  content_type: string;
  size: number;
  version: number;
  description: string;
  /** uwaga przy wyciąganiu tekstu (skan PDF, stary DOC) */
  warning: string;
  has_text: boolean;
  pages: number;
  width: number;
  height: number;
  /** przeglądarka pokaże plik (PDF, obraz) */
  inline: boolean;
  created_at: string;
  updated_at: string;
}

export interface KnowledgeFileVersion {
  id: string;
  number: number;
  name: string;
  size: number;
  current: boolean;
  created_at: string;
}

export interface KnowledgeFileDetail extends KnowledgeFile {
  knowledge_title: string;
  text: string;
  text_truncated: boolean;
  versions: KnowledgeFileVersion[];
}

export interface KnowledgeFilePage {
  items: KnowledgeFile[];
  total: number;
  limits: { max_file_mb: number; file_types: FileGroup[] };
}

export interface UploadResult {
  items: KnowledgeFile[];
  errors: { name: string; message: string }[];
}

export const fileContentUrl = (knowledgeId: string, fileId: string, opts: { version?: string; download?: boolean } = {}): string => {
  const params = new URLSearchParams();
  if (opts.version) params.set("version", opts.version);
  if (opts.download) params.set("download", "1");
  const query = params.toString();
  return `/api/knowledge/${knowledgeId}/files/${fileId}/content${query ? `?${query}` : ""}`;
};

export const sizeText = (bytes: number): string => {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
};

export const DEFAULT_CONFIG: KnowledgeConfig = {
  check_minutes: 60,
  audience: { users: [], roles: [], groups: [] },
  mcp_server_id: "",
  mcp_tools: [],
  recipe: null,
  categories: [],
  max_file_mb: 20,
  file_types: [...FILE_GROUPS],
};

export interface KnowledgeOptions {
  roles: string[];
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
  /** refy elementów nadrzędnych, gdy pozycję wybrano z drzewa */
  trail?: string[];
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
  /** adres całego systemu (MCP): elementy mają podrzędne */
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
