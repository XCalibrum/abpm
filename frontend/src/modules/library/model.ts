// SPDX-License-Identifier: LicenseRef-ABPM
import { File, FileArchive, FileImage, FileSpreadsheet, FileText, type LucideIcon } from "lucide-react";

export const SOURCES = ["chat", "process", "agent", "tool"] as const;
export type Source = (typeof SOURCES)[number];

/** Plik z biblioteki (`GET /api/library/files`). */
export interface LibraryFile {
  id: string;
  name: string;
  media_type: string;
  size: number;
  source: Source;
  run_id: string | null;
  source_ref: string | null;
  agent_id: string | null;
  agent_name: string;
  folder_id: string | null;
  visibility: "private" | "public";
  owner_id: string;
  mine: boolean;
  image: boolean;
  text: boolean;
  created_at: string;
}

export interface LibraryQuery {
  q: string;
  scope: "mine" | "shared";
  /** kilka źródeł naraz jako „a|b” */
  source: string;
  /** data `RRRR-MM-DD` albo pusta */
  from: string;
  to: string;
  sort: "name" | "created";
  dir: "asc" | "desc";
  /** `root`, id folderu albo pusty (wszystkie foldery) */
  folder: string;
  page: number;
  size: number;
}

/** Adres zapytania listy; filtr „do” obejmuje cały podany dzień. */
export function listUrl(x: LibraryQuery): string {
  const p = new URLSearchParams();
  if (x.q.trim()) p.set("q", x.q.trim());
  p.set("scope", x.scope);
  if (x.source) p.set("source", x.source);
  if (x.from) p.set("date_from", `${x.from}T00:00:00Z`);
  if (x.to) p.set("date_to", nextDay(x.to));
  p.set("sort", x.sort === "name" ? (x.dir === "asc" ? "name" : "name_desc") : x.dir === "asc" ? "old" : "new");
  if (x.folder) p.set("folder_id", x.folder);
  p.set("limit", String(x.size));
  p.set("offset", String((x.page - 1) * x.size));
  return `/library/files?${p.toString()}`;
}

function nextDay(date: string): string {
  const d = new Date(`${date}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + 1);
  return `${d.toISOString().slice(0, 10)}T00:00:00Z`;
}

export function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(bytes < 10240 ? 1 : 0)} kB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

export function iconOf(file: Pick<LibraryFile, "image" | "media_type" | "name">): LucideIcon {
  if (file.image) return FileImage;
  const name = file.name.toLowerCase();
  if (/\.(csv|tsv|xlsx?|ods)$/.test(name)) return FileSpreadsheet;
  if (/\.(zip|7z|rar|tar|gz)$/.test(name)) return FileArchive;
  if (file.media_type.startsWith("text/") || /\.(md|txt|docx?|pdf|json|xml|html?)$/.test(name)) return FileText;
  return File;
}

export const downloadHref = (id: string) => `/api/library/files/${id}/download`;
export const previewHref = (id: string) => `/api/library/files/${id}/preview`;
