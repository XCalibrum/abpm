// SPDX-License-Identifier: LicenseRef-ABPM
import { useCallback, useEffect, useState } from "react";
import { api } from "@/shared/api";
import type { AuditInfo } from "./AuthorLine";

export interface FolderItem extends AuditInfo {
  id: string;
  name: string;
  parent_id: string | null;
  owner_id?: string;
  scope?: string;
  visibility?: "private" | "public";
  /** false = cudzy folder: można zajrzeć, nie można zmienić */
  editable?: boolean;
}

/** Ścieżka folderu od korzenia („Rodzic / Dziecko”); pusta dla katalogu głównego. */
export function folderPath(folders: FolderItem[], id: string | null | undefined): string {
  return folderChain(folders, id)
    .map((f) => f.name)
    .join(" / ");
}

/** Foldery od korzenia do wskazanego (włącznie) — do breadcrumba. */
export function folderChain(folders: FolderItem[], id: string | null | undefined): FolderItem[] {
  const byId = new Map(folders.map((f) => [f.id, f]));
  const out: FolderItem[] = [];
  const seen = new Set<string>();
  for (let cur = id ? byId.get(id) : undefined; cur && !seen.has(cur.id); cur = cur.parent_id ? byId.get(cur.parent_id) : undefined) {
    seen.add(cur.id);
    out.unshift(cur);
  }
  return out;
}

/** Foldery jednego rodzaju zasobów (każdy rodzaj ma własne drzewo): agents | processes | skills | knowledge. */
export function useFolders(scope: string | null) {
  const [folders, setFolders] = useState<FolderItem[]>([]);
  /** dla którego rodzaju drzewo już przyszło (bez tego pozycje z folderów wyglądają jak z katalogu głównego) */
  const [loadedScope, setLoadedScope] = useState<string | null>(null);
  const reload = useCallback(
    async () => {
      if (scope === null) return;
      await api<{ items: FolderItem[] }>(`/folders?scope=${scope}`).then(
        (r) => setFolders(r.items),
        () => setFolders([]),
      );
      setLoadedScope(scope);
    },
    [scope],
  );
  useEffect(() => {
    void reload();
  }, [reload]);
  return { folders, reload, loaded: scope === null || loadedScope === scope };
}
