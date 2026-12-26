// SPDX-License-Identifier: LicenseRef-ABPM
import { ShareButton } from "./ShareDialog";
import { Folder, FolderUp, Pencil, Plus, SearchX, Trash2, type LucideIcon } from "lucide-react";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { Button, LinkButton } from "./Button";
import { ConfirmDialog } from "./ConfirmDialog";
import { EmptyState } from "./EmptyState";
import { FilterBar } from "./FilterBar";
import { folderChain, useFolders, type FolderItem } from "./folders";
import { FormPage } from "./FormPage";
import { InputField } from "./InputField";
import { Alert, Page } from "./Page";
import { Segmented } from "./Segmented";
import { Switch } from "./Switch";
import { ImportButton, type TransferKind } from "./TransferButtons";
import { letterCounts, matchesLetter, pageCount, pageSlice, useListSort, useSavedViews, usePageSize, type SavedView } from "./listState";
import { AlphaBar, Pagination, SavedViewsBar } from "./ListControls";
import { Tile, TileGrid, TileIcon, type TableSort, type DragItem, type TileDnd } from "./Tile";

export type Scope = "all" | "mine" | "public";

/** Ustawienia listy zapisywane we własnych widokach. */
interface ListState {
  query: string;
  scope: Scope;
  sort: SortKey;
  /** kierunek; w widokach zapisanych przed jego dodaniem brak, wtedy domyślny dla klucza */
  dir?: SortDir;
  letter: string;
  /** wybrany rodzaj ("" = wszystkie); w widokach zapisanych przed jego dodaniem brak */
  kind?: string;
}
type SortKey = "name" | "updated" | "created";
const SORT_KEYS: readonly SortKey[] = ["name", "created", "updated"];
type SortDir = "asc" | "desc";
/** nazwy od A, daty od najnowszych */
const defaultDir = (key: SortKey): SortDir => (key === "name" ? "asc" : "desc");
const DEFAULT_STATE: ListState = { query: "", scope: "all", sort: "name", dir: "asc", letter: "", kind: "" };

export interface ListToggle<T> {
  id: string;
  label: string;
  /** element przechodzi włączony filtr, gdy `match` zwróci true */
  match: (item: T) => boolean;
}

export interface FolderViewProps<T> {
  /** ścieżka listy (`/agents`, `/processes`, `/config/skills`…) — podwidoki folderu to `{base}/folders/…` */
  base: string;
  /** rodzaj zasobów — własne drzewo folderów (`agents`, `processes`, `skills`, `knowledge`) */
  scope: string;
  title: string;
  /** filtr „Moje / Publiczne” — tylko zasoby, które mają widoczność (domyślnie tak) */
  visibility?: boolean;
  /** dodatkowa zawartość pod kafelkami w katalogu głównym */
  footer?: ReactNode;
  emptyIcon: LucideIcon;
  emptyText: string;
  searchLabel: string;
  newItem: { to: string; label: string };
  /** tylko oglądanie: bez dodawania, importu, edycji i usuwania folderów */
  readOnly?: boolean;
  /** rodzaj elementu z eksportem i importem: na liście pojawia się „Importuj” */
  transfer?: TransferKind;
  /** własne przyciski akcji obok „Nowy folder” (np. import z pliku) */
  extraActions?: (ctx: { fail: (message: string) => void; reload: () => Promise<void> }) => ReactNode;
  fetchItems: (scope: Scope) => Promise<T[]>;
  idOf: (item: T) => string;
  nameOf: (item: T) => string;
  folderOf: (item: T) => string | null | undefined;
  /** ścieżka API zasobu do `PATCH …/meta` (zmiana folderu przez przeciągnięcie) */
  metaPath: (item: T) => string;
  renderTile: (item: T, ctx: { dnd: TileDnd; reload: () => Promise<void>; fail: (message: string) => void }) => ReactNode;
  /** odświeżanie listy co tyle ms, póki widok jest otwarty (np. stan słuchaczy) */
  refreshMs?: number;
  /** przełączalne filtry w panelu „Filtry” (np. „tylko wymagające autoryzacji”); filtrują kafelki zasobów, nie foldery */
  toggles?: ListToggle<T>[];
  /** filtr po rodzaju w panelu „Filtry”: wybór rodzaju pokazuje pasujące zasoby ze wszystkich folderów */
  kinds?: ListKinds<T>;
}

export interface ListKinds<T> {
  of: (item: T) => string;
  /** kolejność i nazwy rodzajów; na liście są tylko te, które występują wśród zasobów */
  options: { value: string; label: string }[];
}

const folderUrl = (base: string, id: string | null) => (id ? `${base}?folder=${id}` : base);

/**
 * Lista zasobów jak katalogi i pliki: widać zawartość jednego folderu (podfoldery i zasoby jako kafelki), breadcrumb
 * prowadzi wyżej, „Wyżej” cofa o poziom. Jedna rzecz naraz — dodawanie folderu i zasobu to osobne podwidoki.
 * Przeciągnięcie kafelka na folder (albo „Wyżej”) przenosi go; szukanie przeszukuje wszystkie foldery.
 */
export function FolderView<T>({ base, scope: folderScope, title, visibility = true, footer, transfer, extraActions, emptyIcon, emptyText, searchLabel, newItem, readOnly = false, fetchItems, idOf, nameOf, folderOf, metaPath, renderTile, refreshMs, toggles, kinds }: FolderViewProps<T>) {
  const t = useT();
  const [items, setItems] = useState<T[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const [query, setQuery] = useState("");
  const [scope, setScope] = useState<Scope>("all");
  const [{ key: sort, dir }, setSorting] = useListSort<SortKey>(base, SORT_KEYS, { key: "name", dir: "asc" });
  const [letter, setLetter] = useState("");
  const [toggleState, setToggleState] = useState<Record<string, boolean>>({});
  const [kind, setKind] = useState("");
  const [viewId, setViewId] = useState("");
  const [size, setSize] = usePageSize();
  const saved = useSavedViews<ListState>(base);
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
  const { folders, reload: reloadFolders } = useFolders(folderScope);
  const current = params.get("folder");
  const searching = query.trim().length > 0;

  const load = () =>
    fetchItems(scope).then(
      (r) => setItems(r),
      (e: unknown) => setError(humanMessage(e)),
    );
  useEffect(() => {
    void load();
    if (!refreshMs) return;
    // ciche odświeżanie: błąd pojedynczego odczytu nie zasłania listy
    const timer = setInterval(() => void fetchItems(scope).then(setItems, () => undefined), refreshMs);
    return () => clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [scope, refreshMs]);

  const chain = useMemo(() => folderChain(folders, current), [folders, current]);
  const here = chain.at(-1) ?? null;
  const hereId = here?.id ?? null;
  const mine = (f: FolderItem | null) => !f || f.editable !== false;
  const subfolders = folders.filter((f) => (f.parent_id ?? null) === hereId);
  const q = query.trim().toLocaleLowerCase("pl");
  // cudzy publiczny element leży w folderze właściciela, którego tu nie ma: pokazujemy go w katalogu głównym
  const known = new Set(folders.map((f) => f.id));
  const homeOf = (i: T) => {
    const folder = folderOf(i) ?? null;
    return folder && known.has(folder) ? folder : null;
  };
  const toggleOn = (toggles ?? []).filter((t) => toggleState[t.id]);
  const kindsShown = kinds?.options.filter((o) => o.value === kind || (items ?? []).some((i) => kinds.of(i) === o.value)) ?? [];
  const kindLabel = kinds?.options.find((o) => o.value === kind)?.label;
  // szukanie i wybrany rodzaj przeszukują wszystkie foldery
  const flat = searching || kind !== "";
  const inScope = (items ?? []).filter((i) => (flat ? nameOf(i).toLocaleLowerCase("pl").includes(q) : homeOf(i) === hereId) && (!kind || kinds?.of(i) === kind) && toggleOn.every((t) => t.match(i)));
  const dateOf = (field: "updated_at" | "created_at") => (i: T) => (i as Record<string, string | undefined>)[field] ?? "";
  const subfoldersAll = flat ? [] : subfolders;
  // litery liczone z całej zawartości widoku (zasoby i podfoldery), żeby pasek nie zmieniał się po wyborze litery
  const letters = letterCounts([...inScope.map(nameOf), ...subfoldersAll.map((f) => f.name)]);
  const matching = inScope.filter((i) => matchesLetter(nameOf(i), letter));
  const sign = dir === "asc" ? 1 : -1;
  const byDate = dateOf(sort === "created" ? "created_at" : "updated_at");
  const sorted = [...matching].sort((a, b) => sign * (sort === "name" ? nameOf(a).localeCompare(nameOf(b), "pl") : byDate(a).localeCompare(byDate(b))) || nameOf(a).localeCompare(nameOf(b), "pl"));
  const foldersField = sort === "name" ? null : sort === "created" ? "created_at" : "updated_at";
  const foldersShown = subfoldersAll
    .filter((f) => matchesLetter(f.name, letter))
    .sort((a, b) => sign * (foldersField ? (a[foldersField] ?? "").localeCompare(b[foldersField] ?? "") : a.name.localeCompare(b.name, "pl")) || a.name.localeCompare(b.name, "pl"));
  // jedna lista stron: najpierw foldery, potem zasoby
  const entries: ({ folder: FolderItem } | { item: T })[] = [...foldersShown.map((folder) => ({ folder })), ...sorted.map((item) => ({ item }))];
  const pages = pageCount(entries.length, size);
  const here_page = Math.min(page, pages);
  const pageEntries = pageSlice(entries, here_page, size);
  const state: ListState = { query, scope, sort, dir, letter, kind };
  const activeView = saved.views.find((v) => v.id === viewId);
  const same = (a: ListState, b: ListState) => a.query === b.query && a.scope === b.scope && a.sort === b.sort && (a.dir ?? defaultDir(a.sort)) === (b.dir ?? defaultDir(b.sort)) && a.letter === b.letter && (a.kind ?? "") === (b.kind ?? "");
  const dirty = activeView ? !same(activeView.state, state) : !same(DEFAULT_STATE, state);
  const apply = (view: SavedView<ListState> | null) => {
    const s = view?.state ?? DEFAULT_STATE;
    setQuery(s.query);
    setScope(s.scope);
    setSorting({ key: s.sort, dir: s.dir ?? defaultDir(s.sort) });
    setLetter(s.letter);
    setKind(s.kind ?? "");
    setViewId(view?.id ?? "");
    setPage(1);
  };
  // zmiana filtra wraca na pierwszą stronę
  const changed = <V,>(set: (v: V) => void) => (v: V) => {
    set(v);
    setPage(1);
  };
  const pickSort = (key: SortKey) => {
    setSorting({ key, dir: defaultDir(key) });
    setPage(1);
  };
  // klik w nagłówek tabeli: nowa kolumna sortuje od domyślnego kierunku, ta sama odwraca
  const headerSort: TableSort = {
    keys: [...SORT_KEYS],
    key: sort,
    dir,
    onSort: (key) => {
      if (key === sort) setSorting({ key: sort, dir: dir === "asc" ? "desc" : "asc" });
      else pickSort(key as SortKey);
      setPage(1);
    },
  };
  const countIn = (folderId: string) => (items ?? []).filter((i) => folderOf(i) === folderId).length + folders.filter((f) => f.parent_id === folderId).length;

  /** Przeniesienie przeciągniętego zasobu albo folderu do folderu `target` (``null`` — katalog główny). */
  const move = async (drag: DragItem, target: string | null) => {
    try {
      if (drag.kind === "folder") await api(`/folders/${drag.id}`, { method: "PUT", body: target ? { parent_id: target } : { to_root: true } });
      else {
        const item = (items ?? []).find((i) => idOf(i) === drag.id);
        if (item) await api(`${metaPath(item)}/meta`, { method: "PATCH", body: target ? { folder_id: target } : { clear_folder: true } });
      }
      await Promise.all([load(), reloadFolders()]);
    } catch (e) {
      setError(humanMessage(e));
    }
  };

  // usunięcie folderu (z kafelka albo z widoku folderu): zawartość trafia piętro wyżej, nic nie ginie
  const [folderToDelete, setFolderToDelete] = useState<FolderItem | null>(null);
  const removeFolder = async () => {
    const target = folderToDelete;
    if (!target) return;
    try {
      await api(`/folders/${target.id}`, { method: "DELETE" });
      setFolderToDelete(null);
      // zawartość folderu trafia piętro wyżej: odświeżamy zasoby i drzewo folderów także wtedy,
      // gdy usuwamy folder, w którym jesteśmy — inaczej po powrocie do rodzica widać stare kafelki
      await Promise.all([load(), reloadFolders()]);
      if (target.id === here?.id) navigate(folderUrl(base, target.parent_id), { replace: true });
    } catch (e) {
      setError(humanMessage(e));
      setFolderToDelete(null);
    }
  };

  const withFolder = (to: string) => (here && mine(here) ? `${to}${to.includes("?") ? "&" : "?"}folder=${here.id}` : to);
  const actions = (
    <>
      {here && !readOnly && mine(here) && <ShareButton kind="folder" id={here.id} name={here.name} visibility={here.visibility} onChanged={reloadFolders} />}
      {here && !readOnly && mine(here) && (
        <Button variant="ghost" aria-label={t("folder.delete")} title={t("folder.delete")} onClick={() => setFolderToDelete(here)}>
          <Trash2 size={14} aria-hidden />
        </Button>
      )}
      {!readOnly && extraActions?.({ fail: setError, reload: load })}
      {!readOnly && transfer && <ImportButton kind={transfer} onImported={() => void load()} onError={setError} />}
      {!readOnly && (
        <>
          <LinkButton to={`${base}/folders/new${here && mine(here) ? `?parent=${here.id}` : ""}`}>
            <Folder size={14} aria-hidden />
            {t("folder.new")}
          </LinkButton>
          <LinkButton to={withFolder(newItem.to)} variant="primary">
            <Plus size={14} aria-hidden />
            {newItem.label}
          </LinkButton>
        </>
      )}
    </>
  );
  const crumbs = here ? [{ label: title, to: base }, ...chain.slice(0, -1).map((f) => ({ label: f.name, to: folderUrl(base, f.id) }))] : undefined;
  const nothing = items !== null && items.length === 0 && folders.length === 0;

  return (
    <Page title={here?.name ?? title} crumbs={crumbs} actions={actions}>
      {error && <Alert>{error}</Alert>}
      {items && !nothing && (
        <>
          <FilterBar viewToggle search={query} onSearch={changed(setQuery)} searchLabel={searchLabel} label={t("filters.title")} active={[...(kindLabel ? [kindLabel] : []), ...(scope !== "all" ? [t(`visibility.scope.${scope}`)] : []), ...(sort !== "name" || dir !== "asc" ? [t(sort === "created" ? "audit.created" : sort === "updated" ? "sort.updated" : "sort.name")] : []), ...toggleOn.map((t) => t.label)]}>
            {kindsShown.length > 0 ? <Segmented label={t("filters.kind")} value={kind} onChange={changed(setKind)} options={[{ value: "", label: t("filters.kind.all") }, ...kindsShown]} /> : undefined}
            {visibility ? <Segmented label={t("visibility.scope")} value={scope} onChange={changed(setScope)} options={(["all", "mine", "public"] as const).map((v) => ({ value: v, label: t(`visibility.scope.${v}`) }))} /> : undefined}
            <Segmented label={t("sort.label")} value={sort === "created" ? "" : sort} onChange={(v) => pickSort(v as SortKey)} options={[{ value: "name", label: t("sort.name") }, { value: "updated", label: t("sort.updated") }]} />
            {(toggles ?? []).map((t) => (
              <Switch key={t.id} label={t.label} checked={Boolean(toggleState[t.id])} onChange={(on) => { setToggleState((prev) => ({ ...prev, [t.id]: on })); setPage(1); }} />
            ))}
          </FilterBar>
          <AlphaBar letters={letters} value={letter} onChange={changed(setLetter)} />
          <SavedViewsBar
            views={saved.views}
            activeId={viewId}
            dirty={dirty}
            onApply={apply}
            onSave={(name, id) => setViewId(saved.save(name, state, id).id)}
            onRemove={(id) => {
              saved.remove(id);
              apply(null);
            }}
          />
        </>
      )}
      {nothing && <EmptyState icon={emptyIcon} text={emptyText} />}
      {items && !nothing && (
        <TileGrid label={here?.name ?? title} sort={headerSort}>
          {!flat && here && <Tile variant="folder" to={folderUrl(base, here.parent_id)} mark={<TileIcon icon={FolderUp} />} title={t("folder.up")} subtitle={here.parent_id ? folders.find((f) => f.id === here.parent_id)?.name : title} dnd={{ onDropItem: (d) => void move(d, here.parent_id) }} />}
          {pageEntries.map((entry) => {
            if ("item" in entry) {
              const i = entry.item;
              return <FragmentKey key={idOf(i)}>{renderTile(i, { dnd: { item: { kind: "item", id: idOf(i) } }, reload: load, fail: setError })}</FragmentKey>;
            }
            const f = entry.folder;
            return (
              <Tile
                key={f.id}
                variant="folder"
                to={folderUrl(base, f.id)}
                mark={<TileIcon icon={Folder} />}
                title={f.name}
                audit={f}
                subtitle={t("folder.count", { count: countIn(f.id) })}
                dnd={mine(f) ? { item: { kind: "folder", id: f.id }, onDropItem: (d) => void move(d, f.id) } : undefined}
                action={
                  readOnly || !mine(f) ? undefined : (
                  <span className="flex gap-1">
                    <ShareButton kind="folder" id={f.id} name={f.name} visibility={f.visibility} onChanged={reloadFolders} />
                    <LinkButton to={`${base}/folders/${f.id}`} variant="ghost" aria-label={`${t("folder.edit")}: ${f.name}`} className="h-7 w-7 p-0">
                      <Pencil size={14} aria-hidden />
                    </LinkButton>
                    <Button variant="ghost" aria-label={`${t("folder.delete")}: ${f.name}`} title={t("folder.delete")} className="h-7 w-7 p-0" onClick={() => setFolderToDelete(f)}>
                      <Trash2 size={14} aria-hidden />
                    </Button>
                  </span>
                  )
                }
              />
            );
          })}
        </TileGrid>
      )}
      {items && !nothing && <Pagination page={here_page} size={size} total={entries.length} onPage={setPage} onSize={changed(setSize)} />}
      {!here && footer}
      <ConfirmDialog
        open={folderToDelete !== null}
        onOpenChange={(o) => !o && setFolderToDelete(null)}
        title={t("folder.delete_title")}
        message={folderToDelete ? (countIn(folderToDelete.id) === 0 ? t("folder.delete_confirm", { name: folderToDelete.name }) : t("folder.delete_confirm_moves", { name: folderToDelete.name, count: countIn(folderToDelete.id) })) : ""}
        confirmLabel={t("common.delete")}
        onConfirm={removeFolder}
      />
      {items && !nothing && entries.length === 0 && <EmptyState icon={SearchX} text={t("folder.none_found")} />}
    </Page>
  );
}

function FragmentKey({ children }: { children: ReactNode }) {
  return <>{children}</>;
}

/** Folder (podwidok `{base}/folders/new?parent=` i `{base}/folders/:folderId`): nazwa, a przy edycji także usunięcie. */
export function FolderFormPage({ base, scope, titleKey }: { base: string; scope: string; titleKey: string }) {
  const t = useT();
  const title = t(titleKey);
  const navigate = useNavigate();
  const { folderId } = useParams();
  const [params] = useSearchParams();
  const { folders } = useFolders(scope);
  const existing = folders.find((f) => f.id === folderId);
  const parent = existing ? existing.parent_id : params.get("parent");
  const [name, setName] = useState("");
  const [loaded, setLoaded] = useState(false);
  const [errors, setErrors] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (existing && !loaded) {
      setName(existing.name);
      setLoaded(true);
    }
  }, [existing, loaded]);
  const back = folderUrl(base, parent);
  const chain = folderChain(folders, parent);

  const save = async () => {
    setBusy(true);
    try {
      if (folderId) await api(`/folders/${folderId}`, { method: "PUT", body: { name } });
      else await api("/folders", { method: "POST", body: { name, scope, parent_id: parent } });
      navigate(back, { replace: true });
    } catch (e) {
      setErrors([humanMessage(e)]);
    } finally {
      setBusy(false);
    }
  };
  return (
    <>
      <FormPage
        title={folderId ? t("folder.edit") : t("folder.new")}
        audit={existing}
        crumbs={[{ label: title, to: base }, ...chain.map((f) => ({ label: f.name, to: folderUrl(base, f.id) }))]}
        cancelTo={back}
        onSubmit={save}
        busy={busy}
        errors={errors}
      >
        <InputField label={t("folder.name")} value={name} onChange={setName} required />
      </FormPage>
    </>
  );
}
