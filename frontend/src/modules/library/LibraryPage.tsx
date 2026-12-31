// SPDX-License-Identifier: LicenseRef-ABPM
import { Download, Folder, FolderUp, Library as LibraryIcon, Pencil, SearchX, Trash2 } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { Alert, Button, ConfirmDialog, EmptyState, FilterBar, folderChain, folderPath, PAGE_SIZES, LinkButton, Page, Pagination, ProgressIndicator, MultiSegmented, Segmented, ShareButton, Tile, TileGrid, TileIcon, useFolders, useListSort, usePageSize, type DragItem, type FolderItem, type TableSort, FilterRow } from "@/modules/design_system";
import { useAccess } from "@/modules/shell";
import { api, humanMessage } from "@/shared/api";
import { pageParams, searchParam, useAssistantList } from "@/shared/assistantList";
import { useT } from "@/shared/i18n";
import { downloadHref, formatSize, iconOf, listUrl, SOURCES, type LibraryFile, type LibraryQuery } from "./model";
import { useFilterState } from "@/shared/filterState";
import { splitValues } from "@/shared/filterValues";

const folderUrl = (id: string | null) => (id ? `/library?folder=${id}` : "/library");
const day = (iso: string) => new Date(iso).toLocaleDateString("pl-PL");

/**
 * Biblioteka: pliki wytworzone przez agentów, w folderach, jako kafelki albo tabela. Szukanie, źródło i daty działają
 * na serwerze (lista może urosnąć do tysięcy plików), a strony pobierają tylko to, co widać.
 */
export function LibraryPage() {
  const t = useT();
  const navigate = useNavigate();
  const { allows } = useAccess();
  const canManage = allows("library.manage");
  const [params, setParams] = useSearchParams();
  const current = params.get("folder");
  const page = Math.max(1, Number(params.get("page")) || 1);
  const setPage = (p: number) =>
    setParams(
      (prev) => {
        const out = new URLSearchParams(prev);
        if (p > 1) out.set("page", String(p));
        else out.delete("page");
        return out;
      },
      { replace: true },
    );
  const { folders, reload: reloadFolders, loaded: foldersLoaded } = useFolders("library");
  const [query, setQuery] = useFilterState("query", "");
  const [debounced, setDebounced] = useState(() => query);
  const [scope, setScope] = useFilterState<"mine" | "shared">("scope", "mine");
  const [source, setSource] = useFilterState("source", "");
  const [from, setFrom] = useFilterState("from", "");
  const [to, setTo] = useFilterState("to", "");
  const [{ key: sort, dir }, setSorting] = useListSort<"name" | "created">("/library", ["name", "created"], { key: "created", dir: "desc" });
  const [size, setSize] = usePageSize();
  /** `place`: folder i zakres, z których są pliki (po przejściu dalej nie pokazujemy poprzednich) */
  const [loaded, setData] = useState<{ place: string; items: LibraryFile[]; total: number; folder_counts?: Record<string, number> } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [folderToDelete, setFolderToDelete] = useState<FolderItem | null>(null);
  const [fileToDelete, setFileToDelete] = useState<LibraryFile | null>(null);

  useEffect(() => {
    const timer = setTimeout(() => setDebounced(query), 250);
    return () => clearTimeout(timer);
  }, [query]);

  // filtry szukają we wszystkich folderach, bez nich widać jeden folder
  const filtering = debounced.trim() !== "" || source !== "" || from !== "" || to !== "";
  const chain = useMemo(() => folderChain(folders, current), [folders, current]);
  const here = chain.at(-1) ?? null;
  const hereId = here?.id ?? null;
  const mine = (f: FolderItem | null) => !f || f.editable !== false;
  const folderParam = scope === "shared" || filtering ? "" : (hereId ?? "root");
  const request: LibraryQuery = { q: debounced, scope, source, from, to, sort, dir, folder: folderParam, page, size };
  const url = listUrl(request);
  const place = `${scope}|${folderParam}`;
  const waiting = current !== null && !foldersLoaded;
  const data = !waiting && loaded?.place === place ? loaded : null;

  const load = useCallback(
    (signal?: AbortSignal) =>
      waiting ? Promise.resolve() : api<{ items: LibraryFile[]; total: number; folder_counts?: Record<string, number> }>(url, { signal }).then(
        (r) => {
          setData({ ...r, place });
          setError(null);
        },
        (e: unknown) => {
          if ((e as Error).name !== "AbortError") setError(humanMessage(e));
        },
      ),
    [url, place, waiting],
  );
  useEffect(() => {
    const ctrl = new AbortController();
    void load(ctrl.signal);
    return () => ctrl.abort();
  }, [load]);

  const subfolders = scope === "mine" && !filtering ? folders.filter((f) => (f.parent_id ?? null) === hereId).sort((a, b) => a.name.localeCompare(b.name, "pl")) : [];
  const changed = <V,>(set: (v: V) => void) => (v: V) => {
    set(v);
    setPage(1);
  };
  const reloadAll = async () => {
    await Promise.all([load(), reloadFolders()]);
  };

  const move = async (drag: DragItem, target: string | null) => {
    try {
      if (drag.kind === "folder") await api(`/folders/${drag.id}`, { method: "PUT", body: target ? { parent_id: target } : { to_root: true } });
      else await api(`/library/files/${drag.id}`, { method: "PATCH", body: target ? { folder_id: target } : { clear_folder: true } });
      await reloadAll();
    } catch (e) {
      setError(humanMessage(e));
    }
  };
  const removeFolder = async () => {
    const target = folderToDelete;
    if (!target) return;
    try {
      await api(`/folders/${target.id}`, { method: "DELETE" });
      setFolderToDelete(null);
      await reloadAll();
      if (target.id === here?.id) navigate(folderUrl(target.parent_id), { replace: true });
    } catch (e) {
      setError(humanMessage(e));
      setFolderToDelete(null);
    }
  };
  const removeFile = async () => {
    const target = fileToDelete;
    if (!target) return;
    try {
      await api(`/library/files/${target.id}`, { method: "DELETE" });
      setFileToDelete(null);
      await load();
    } catch (e) {
      setError(humanMessage(e));
      setFileToDelete(null);
    }
  };

  const sorting: TableSort = {
    keys: ["name", "created"],
    key: sort,
    dir,
    onSort: (key) => {
      if (key === sort) setSorting({ key: sort, dir: dir === "asc" ? "desc" : "asc" });
      else setSorting({ key: key as "name" | "created", dir: key === "name" ? "asc" : "desc" });
      setPage(1);
    },
  };

  useAssistantList({
    params: [
      searchParam(t, query, changed(setQuery)),
      folders.length > 0 && { key: "folder", label: t("view.param.folder"), value: hereId ?? "", set: (id: string) => navigate(folderUrl(id || null)), options: [{ value: "", label: t("nav.library") }, ...folders.map((f) => ({ value: f.id, label: folderPath(folders, f.id) }))] },
      { key: "scope", label: t("library.scope"), value: scope, set: changed(setScope), options: (["mine", "shared"] as const).map((v) => ({ value: v as string, label: t(`library.scope.${v}`) })) },
      { key: "source", label: t("library.source"), value: source, multi: true, set: (v: string) => changed(setSource)(v), options: [{ value: "", label: t("library.source.all") }, ...SOURCES.map((s) => ({ value: s as string, label: t(`library.source.${s}`) }))] },
      { key: "from", label: t("library.from"), value: from, type: "date", set: changed(setFrom) },
      { key: "to", label: t("library.to"), value: to, type: "date", set: changed(setTo) },
      { key: "sort", label: t("view.param.sort"), value: sort, set: (v: "name" | "created") => (setSorting({ key: v, dir: v === "name" ? "asc" : "desc" }), setPage(1)), options: [{ value: "name", label: t("sort.name") }, { value: "created", label: t("audit.created") }] },
      { key: "dir", label: t("view.param.dir"), value: dir, set: (v: "asc" | "desc") => (setSorting({ key: sort, dir: v }), setPage(1)), options: (["asc", "desc"] as const).map((v) => ({ value: v as string, label: t(`view.param.${v}`) })) },
      ...pageParams(t, page, setPage, size, changed(setSize), PAGE_SIZES.tiles),
    ],
    total: data?.total,
    items: (data?.items ?? []).map((f) => ({ id: f.id, name: f.name })),
    open: "/library/{id}",
    ready: data !== null && debounced === query,
  });

  const actions = canManage && scope === "mine" && (
    <>
      {here && mine(here) && <ShareButton kind="folder" id={here.id} name={here.name} visibility={here.visibility} onChanged={reloadFolders} />}
      {here && mine(here) && (
        <Button variant="ghost" aria-label={t("folder.delete")} title={t("folder.delete")} onClick={() => setFolderToDelete(here)}>
          <Trash2 size={14} aria-hidden />
        </Button>
      )}
      <LinkButton to={`/library/folders/new${here && mine(here) ? `?parent=${here.id}` : ""}`} variant="primary">
        <Folder size={14} aria-hidden />
        {t("folder.new")}
      </LinkButton>
    </>
  );
  const crumbs = here ? [{ label: t("nav.library"), to: "/library" }, ...chain.slice(0, -1).map((f) => ({ label: f.name, to: folderUrl(f.id) }))] : undefined;
  const empty = data !== null && data.total === 0 && subfolders.length === 0 && !filtering && scope === "mine" && folders.length === 0;
  const countIn = (id: string) => folders.filter((f) => f.parent_id === id).length + (data?.folder_counts?.[id] ?? 0);
  const activeFilters = [
    ...(scope !== "mine" ? [t("library.scope.shared")] : []),
    ...splitValues(source).map((s) => t(`library.source.${s}`)),
    ...(from || to ? [[from, to].filter(Boolean).join(" - ")] : []),
  ];

  return (
    <Page title={here?.name ?? t("nav.library")} crumbs={crumbs} actions={actions || undefined}>
      {error && <Alert>{error}</Alert>}
      {!empty && (
        <FilterBar viewToggle search={query} onSearch={changed(setQuery)} searchLabel={t("library.search")} label={t("filters.title")} active={activeFilters}>
          <FilterRow label={t("library.scope")}>
            <Segmented chips label={t("library.scope")} value={scope} onChange={changed(setScope)} options={(["mine", "shared"] as const).map((v) => ({ value: v, label: t(`library.scope.${v}`) }))} />
          </FilterRow>
          <FilterRow label={t("library.source")}>
            <MultiSegmented label={t("library.source")} value={source} onChange={changed(setSource)} allLabel={t("library.source.all")} options={SOURCES.map((s) => ({ value: s, label: t(`library.source.${s}`) }))} />
          </FilterRow>
          <FilterRow label={t("library.date")}>
            <label className="flex items-center gap-2">
              <span className="text-muted">{t("library.from")}</span>
              <input type="date" value={from} max={to || undefined} onChange={(e) => changed(setFrom)(e.target.value)} className="rounded-md border border-field bg-surface px-2.5 py-1 text-sm" />
            </label>
            <label className="flex items-center gap-2">
              <span className="text-muted">{t("library.to")}</span>
              <input type="date" value={to} min={from || undefined} onChange={(e) => changed(setTo)(e.target.value)} className="rounded-md border border-field bg-surface px-2.5 py-1 text-sm" />
            </label>
          </FilterRow>
        </FilterBar>
      )}
      <ProgressIndicator active={!error && data === null} />
      {empty && <EmptyState icon={LibraryIcon} text={t("library.empty")} />}
      {!empty && data && (
        <TileGrid label={here?.name ?? t("nav.library")} sort={sorting}>
          {!filtering && scope === "mine" && here && (
            <Tile variant="folder" to={folderUrl(here.parent_id)} mark={<TileIcon icon={FolderUp} />} title={t("folder.up")} subtitle={here.parent_id ? folders.find((f) => f.id === here.parent_id)?.name : t("nav.library")} dnd={canManage ? { onDropItem: (d) => void move(d, here.parent_id) } : undefined} />
          )}
          {subfolders.map((f) => (
            <Tile
              key={f.id}
              variant="folder"
              to={folderUrl(f.id)}
              mark={<TileIcon icon={Folder} />}
              title={f.name}
              audit={f}
              subtitle={t("folder.count", { count: countIn(f.id) })}
              dnd={canManage && mine(f) ? { item: { kind: "folder", id: f.id }, onDropItem: (d) => void move(d, f.id) } : undefined}
              action={
                canManage && mine(f) ? (
                  <span className="flex gap-1">
                    <ShareButton kind="folder" id={f.id} name={f.name} visibility={f.visibility} onChanged={reloadFolders} />
                    <LinkButton to={`/library/folders/${f.id}`} variant="ghost" aria-label={`${t("folder.edit")}: ${f.name}`} className="h-7 w-7 p-0">
                      <Pencil size={14} aria-hidden />
                    </LinkButton>
                    <Button variant="ghost" aria-label={`${t("folder.delete")}: ${f.name}`} title={t("folder.delete")} className="h-7 w-7 p-0" onClick={() => setFolderToDelete(f)}>
                      <Trash2 size={14} aria-hidden />
                    </Button>
                  </span>
                ) : undefined
              }
            />
          ))}
          {data.items.map((f) => (
            <Tile
              key={f.id}
              to={`/library/${f.id}`}
              mark={<TileIcon icon={iconOf(f)} />}
              title={f.name}
              subtitle={f.agent_name || t(`library.source.${f.source}`)}
              dnd={canManage && f.mine ? { item: { kind: "item", id: f.id } } : undefined}
              meta={[formatSize(f.size), t(`library.source.${f.source}`), day(f.created_at)]}
              audit={{ created_at: f.created_at, updated_at: f.created_at }}
              action={
                <span className="flex gap-1">
                  <a href={downloadHref(f.id)} aria-label={`${t("library.download")}: ${f.name}`} title={t("library.download")} className="inline-flex h-7 w-7 items-center justify-center rounded-md text-muted hover:bg-raised hover:text-text">
                    <Download size={14} aria-hidden />
                  </a>
                  {f.mine && canManage && (
                    <>
                      <ShareButton kind="library_file" id={f.id} name={f.name} visibility={f.visibility} onChanged={load} />
                      <Button variant="ghost" aria-label={`${t("common.delete")}: ${f.name}`} title={t("common.delete")} className="h-7 w-7 p-0" onClick={() => setFileToDelete(f)}>
                        <Trash2 size={14} aria-hidden />
                      </Button>
                    </>
                  )}
                </span>
              }
            />
          ))}
        </TileGrid>
      )}
      {data && !empty && data.total === 0 && subfolders.length === 0 && <EmptyState icon={SearchX} text={t("library.none_found")} />}
      {data && !empty && <Pagination top page={Math.min(page, Math.max(1, Math.ceil(data.total / size)))} size={size} total={data.total} onPage={setPage} onSize={changed(setSize)} />}
      <ConfirmDialog
        open={folderToDelete !== null}
        onOpenChange={(o) => !o && setFolderToDelete(null)}
        title={t("folder.delete_title")}
        message={folderToDelete ? (countIn(folderToDelete.id) === 0 ? t("folder.delete_confirm", { name: folderToDelete.name }) : t("folder.delete_confirm_moves", { name: folderToDelete.name, count: countIn(folderToDelete.id) })) : ""}
        confirmLabel={t("common.delete")}
        onConfirm={removeFolder}
      />
      <ConfirmDialog
        open={fileToDelete !== null}
        onOpenChange={(o) => !o && setFileToDelete(null)}
        title={t("library.delete_title")}
        message={fileToDelete ? t("library.delete_confirm", { name: fileToDelete.name }) : ""}
        confirmLabel={t("common.delete")}
        onConfirm={removeFile}
      />
    </Page>
  );
}
