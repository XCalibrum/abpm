// SPDX-License-Identifier: LicenseRef-ABPM
import { textField, useAssistantForm } from "@/shared/assistantForm";
import { ShareButton } from "./ShareDialog";
import { Folder, FolderUp, Pencil, Plus, SearchX, Trash2, type LucideIcon } from "lucide-react";
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { api, humanMessage } from "@/shared/api";
import { letterParam, pageParams, savedViewParams, searchParam, useAssistantList, type ListParam } from "@/shared/assistantList";
import { useT } from "@/shared/i18n";
import { Button, LinkButton } from "./Button";
import { ConfirmDialog } from "./ConfirmDialog";
import { EmptyState } from "./EmptyState";
import { FilterBar } from "./FilterBar";
import { FilterRow } from "./FilterRow";
import { MultiSegmented } from "./MultiFilter";
import { folderChain, folderPath, useFolders, type FolderItem } from "./folders";
import { FormPage } from "./FormPage";
import { InputField } from "./InputField";
import { Alert, Page } from "./Page";
import { Segmented } from "./Segmented";
import { ProgressIndicator } from "./ProgressIndicator";
import { useReadOnly } from "./readOnly";
import { Switch } from "./Switch";
import { ImportButton, type TransferKind } from "./TransferButtons";
import { PAGE_SIZES, letterCounts, matchesLetter, pageCount, pageSlice, shownColumns, useListColumns, useListSort, useSavedViews, usePageSize, type SavedView } from "./listState";
import { AlphaBar, Pagination, SavedViewsMenu } from "./ListControls";
import { SpotlightContext, Tile, TileGrid, TileIcon, type TableColumn, type TableSort, type DragItem, type TileDnd } from "./Tile";
import { useFilterState } from "@/shared/filterState";
import { useSpotlight } from "@/shared/spotlight";
import { splitValues } from "@/shared/filterValues";

export type Scope = "all" | "mine" | "public";

/** Ustawienia listy zapisywane we własnych widokach. */
interface ListState {
  query: string;
  scope: Scope;
  sort: SortKey;
  /** kierunek; w widokach zapisanych przed jego dodaniem brak, wtedy domyślny dla klucza */
  dir?: SortDir;
  letter: string;
  /** filtry listy (nazwa parametru → wartość); w dawnych widokach brak */
  filters?: Record<string, string>;
  /** widoczne kolumny tabeli w kolejności; w dawnych widokach brak (kolumny bez zmian) */
  columns?: string[];
  /** wybrany rodzaj ("" = wszystkie); w widokach zapisanych przed jego dodaniem brak */
  kind?: string;
}
const sameFilters = (a: Record<string, string> = {}, b: Record<string, string> = {}) => JSON.stringify(Object.entries(a).sort()) === JSON.stringify(Object.entries(b).sort());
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

/** Filtr listy stronicowanej na serwerze: `id` to parametr zapytania, wartość "" wyłącza filtr. */
export interface ListFilter<M = unknown> {
  id: string;
  label: string;
  /** opis włączonego filtra na przycisku „Filtry” */
  summary: (value: string) => string;
  /** kontrolka w panelu filtrów; `meta` to odpowiedź serwera (np. modele w użyciu) */
  control: (value: string, onChange: (value: string) => void, meta: M | null) => ReactNode;
  /** jak agent na ekranie ustawia ten filtr (bez tego: dowolny tekst) */
  assistant?: Pick<ListParam, "options" | "resolve" | "hint" | "multi">;
}

/** Strona listy z serwera (`GET …?in_folder&q&letter&sort&dir&limit&offset` i filtry). */
export interface PagedItems<T> {
  items: T[];
  total: number;
  letters: [string, number][];
  folder_counts: Record<string, number>;
  all_total: number;
}

export interface FolderViewProps<T> {
  /** ścieżka listy (`/agents`, `/processes`, `/config/skills`…) — podwidoki folderu to `{base}/folders/…` */
  base: string;
  /** rodzaj zasobów — własne drzewo folderów (`agents`, `processes`, `skills`, `knowledge`) */
  scope: string;
  title: string;
  /** filtr „Moje / Publiczne” — tylko zasoby, które mają widoczność (domyślnie tak) */
  visibility?: boolean;
  /** zawartość nad listą, np. zakładki ekranu */
  header?: ReactNode;
  /** lista bez katalogów (zasoby wyliczane, których nie da się przenosić) */
  folders?: boolean;
  /** dodatkowa zawartość pod kafelkami w katalogu głównym */
  footer?: ReactNode;
  emptyIcon: LucideIcon;
  emptyText: string;
  searchLabel: string;
  newItem: { to: string; label: string };
  /** tylko oglądanie: bez dodawania, importu, edycji i usuwania folderów */
  readOnly?: boolean;
  /** ukrywa foldery, w których (razem z podfolderami) nie ma żadnego elementu; tylko z `fetchItems` */
  hideEmpty?: boolean;
  /** akcje do samego oglądania, widoczne także bez uprawnienia do zmiany */
  viewActions?: ReactNode;
  /** rodzaj elementu z eksportem i importem: na liście pojawia się „Importuj” */
  transfer?: TransferKind;
  /** własne przyciski akcji obok „Nowy folder” (np. import z pliku) */
  extraActions?: (ctx: { fail: (message: string) => void; reload: () => Promise<void>; /** adres nowego elementu w otwartym folderze */ withFolder: (to: string) => string }) => ReactNode;
  /** cała lista naraz (filtrowanie i strony w przeglądarce) */
  fetchItems?: (scope: Scope) => Promise<T[]>;
  /** strony, szukanie, sortowanie i filtry na serwerze (zamiast `fetchItems`) */
  fetchPage?: (query: URLSearchParams) => Promise<PagedItems<T>>;
  /** filtry po stronie serwera (tylko z `fetchPage`); włączony filtr przeszukuje wszystkie foldery */
  filters?: ListFilter<never>[];
  /** dodatkowe kolumny tabeli, domyślnie ukryte */
  columns?: TableColumn[];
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
export function FolderView<T>({ base, scope: folderScope, title, visibility = true, header, folders: withFolders = true, footer, transfer, extraActions, viewActions, emptyIcon, emptyText, searchLabel, newItem, readOnly: viewOnly = false, hideEmpty = false, fetchItems, fetchPage, filters, columns, idOf, nameOf, folderOf, metaPath, renderTile, refreshMs, toggles, kinds }: FolderViewProps<T>) {
  const t = useT();
  const readOnly = useReadOnly() || viewOnly;
  const [items, setItems] = useState<T[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const [query, setQuery] = useFilterState("query", "");
  const [scope, setScope] = useFilterState<Scope>("scope", "all");
  const [{ key: sort, dir }, setSorting] = useListSort<SortKey>(base, SORT_KEYS, { key: "name", dir: "asc" });
  const [letter, setLetter] = useFilterState("letter", "");
  const [toggleState, setToggleState] = useFilterState<Record<string, boolean>>("toggles", {});
  const [kind, setKind] = useFilterState("kind", "");
  const [viewId, setViewId] = useFilterState("view", "");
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
  const { folders: allFolders, reload: reloadFolders, loaded: foldersLoaded } = useFolders(withFolders ? folderScope : null);
  const folders = useMemo(() => {
    if (!hideEmpty) return allFolders;
    const used = new Set((items ?? []).flatMap((i) => folderChain(allFolders, folderOf(i)).map((f) => f.id)));
    return allFolders.filter((f) => used.has(f.id));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [allFolders, items, hideEmpty]);
  const current = params.get("folder");
  const [filterValues, setFilterValues] = useFilterState<Record<string, string>>("filters", {});
  const [savedColumns, setColumns] = useListColumns();
  const activeFilters = (filters ?? []).filter((f) => filterValues[f.id]);
  const searching = query.trim().length > 0;
  /** szukanie, rodzaj i filtry pokazują wyniki ze wszystkich folderów */
  const flat = searching || kind !== "" || activeFilters.length > 0;
  const server = fetchPage !== undefined;
  const [needle, setNeedle] = useState(() => query.trim());
  useEffect(() => {
    const timer = setTimeout(() => setNeedle(query.trim()), 250);
    return () => clearTimeout(timer);
  }, [query]);
  const [data, setData] = useState<PagedItems<T> | null>(null);
  /** którego folderu dotyczą pobrane pozycje: po przejściu dalej nie pokazujemy cudzej zawartości */
  const [dataFolder, setDataFolder] = useState<string | null>(null);
  const sequence = useRef(0);
  /** zapytanie, dla którego serwer już odpowiedział (czat na ekranie czeka na wczytanie po zmianie) */
  const [loadedKey, setLoadedKey] = useState("");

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
  const kindsShown = kinds?.options.filter((o) => splitValues(kind).includes(o.value) || (items ?? []).some((i) => kinds.of(i) === o.value)) ?? [];
  const kindLabel = kinds?.options.filter((o) => splitValues(kind).includes(o.value)).map((o) => o.label).join(", ");
  const inScope = (items ?? []).filter((i) => (flat ? nameOf(i).toLocaleLowerCase("pl").includes(q) : homeOf(i) === hereId) && (!kind || splitValues(kind).includes(kinds?.of(i) ?? "")) && toggleOn.every((t) => t.match(i)));
  const dateOf = (field: "updated_at" | "created_at") => (i: T) => (i as Record<string, string | undefined>)[field] ?? "";
  const subfoldersAll = flat ? [] : subfolders;
  // litery liczone z całej zawartości widoku (zasoby i podfoldery), żeby pasek nie zmieniał się po wyborze litery
  const letters = letterCounts([...(server ? [] : inScope.map(nameOf)), ...subfoldersAll.map((f) => f.name)]);
  if (server) {
    for (const [l, n] of data?.letters ?? []) {
      const at = letters.findIndex(([x]) => x === l);
      if (at >= 0) letters[at] = [l, letters[at]![1] + n];
      else letters.push([l, n]);
    }
    letters.sort(([a], [b]) => (a === "#" ? 1 : b === "#" ? -1 : a.localeCompare(b, "pl")));
  }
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
  // z serwera: najpierw foldery (mamy je wszystkie), a resztę strony dopełnia serwer od właściwego miejsca
  const folderRows = foldersShown.slice((page - 1) * size, page * size);
  const itemOffset = Math.max(0, (page - 1) * size - foldersShown.length);
  const request = new URLSearchParams({ scope, sort, dir, limit: String(size - folderRows.length), offset: String(itemOffset) });
  if (!flat) request.set("in_folder", current && known.has(current) ? current : "root");
  if (needle) request.set("q", needle);
  if (letter) request.set("letter", letter);
  for (const f of activeFilters) request.set(f.id, filterValues[f.id]!);
  const requestKey = server ? request.toString() : "";
  const stale = server && data !== null && dataFolder !== request.get("in_folder");
  // wejście prosto do folderu: przed drzewem folderów nie wiemy, co gdzie leży, i pokazalibyśmy wszystko
  const waiting = current !== null && !foldersLoaded;
  const listed = foldersLoaded ? items : null;
  const found = server && !stale ? data : null;
  const total = server ? foldersShown.length + (found?.total ?? 0) : entries.length;
  const pages = pageCount(total, size);
  const here_page = Math.min(page, pages);
  const pageEntries: typeof entries = server ? [...folderRows.map((folder) => ({ folder })), ...(found?.items ?? []).map((item) => ({ item }))] : pageSlice(entries, here_page, size);

  const load = async () => {
    if (waiting && fetchPage) return;
    const mine = ++sequence.current;
    try {
      if (fetchPage) {
        const r = await fetchPage(new URLSearchParams(requestKey));
        if (mine !== sequence.current) return;
        setData({ ...r, total: r.total ?? r.items.length, letters: r.letters ?? [], folder_counts: r.folder_counts ?? {}, all_total: r.all_total ?? r.total ?? r.items.length });
        setDataFolder(new URLSearchParams(requestKey).get("in_folder"));
        setItems(r.items);
        setLoadedKey(requestKey);
      } else if (fetchItems) setItems(await fetchItems(scope));
    } catch (e) {
      setError(humanMessage(e));
      setLoadedKey(requestKey);
    }
  };
  /** Ponowny odczyt tego samego widoku bez komunikatu o błędzie (stan słuchaczy, terminy). */
  const refresh = async () => {
    if (!fetchPage) return void (await fetchItems?.(scope).then(setItems, () => undefined));
    const mine = sequence.current;
    const r = await fetchPage(new URLSearchParams(requestKey)).catch(() => null);
    // w tym czasie zmienił się widok: nowe pobranie ma pierwszeństwo
    if (!r || mine !== sequence.current) return;
    setData({ ...r, total: r.total ?? r.items.length, letters: r.letters ?? [], folder_counts: r.folder_counts ?? {}, all_total: r.all_total ?? r.total ?? r.items.length });
    setItems(r.items);
  };
  useEffect(() => {
    void load();
    if (!refreshMs) return;
    // ciche odświeżanie: błąd pojedynczego odczytu nie zasłania listy
    const timer = setInterval(() => void refresh(), refreshMs);
    return () => clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [scope, refreshMs, requestKey, waiting]);
  // strona za końcem (np. po usunięciu ostatniego elementu) wraca na ostatnią
  useEffect(() => {
    if (server && !stale && data && page > 1 && data.items.length === 0 && folderRows.length === 0) setPage(pageCount(foldersShown.length + data.total, size));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data]);

  // wskazany element (krok „Prezentuj”): filtry są zawieszone, więc wystarczy otworzyć jego folder i stronę
  const spot = useSpotlight();
  const pointed = spot?.base === base ? spot : null;
  const [located, setLocated] = useState(0);
  useEffect(() => {
    if (!pointed || pointed.nonce === located) return;
    let off = false;
    setNeedle("");
    void locate(pointed.id, pointed.name).then(
      (at) => {
        if (off) return;
        setLocated(pointed.nonce);
        if (!at) return;
        const out = new URLSearchParams();
        if (at.folder) out.set("folder", at.folder);
        if (at.page > 1) out.set("page", String(at.page));
        setParams(out, { replace: true });
      },
      () => undefined,
    );
    return () => {
      off = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pointed?.nonce]);
  /** Folder i numer strony, na której przy bieżącym sortowaniu leży element; `null`, gdy go nie ma. */
  const locate = async (id: string, name: string): Promise<{ folder: string | null; page: number } | null> => {
    const all = (await api<{ items: FolderItem[] }>(`/folders?scope=${folderScope}`)).items;
    const ids = new Set(all.map((f) => f.id));
    const home = (i: T) => {
      const folder = folderOf(i) ?? null;
      return folder && ids.has(folder) ? folder : null;
    };
    const pageOf = (folder: string | null, index: number) => ({ folder, page: Math.floor((all.filter((f) => (f.parent_id ?? null) === folder).length + index) / size) + 1 });
    if (!fetchPage) {
      const list = (await fetchItems?.("all")) ?? [];
      const item = list.find((i) => idOf(i) === id);
      if (!item) return null;
      const folder = home(item);
      const at = (i: T) => (sort === "name" ? "" : dateOf(sort === "created" ? "created_at" : "updated_at")(i));
      const order = list.filter((i) => home(i) === folder).sort((a, b) => (dir === "asc" ? 1 : -1) * (sort === "name" ? nameOf(a).localeCompare(nameOf(b), "pl") : at(a).localeCompare(at(b))) || nameOf(a).localeCompare(nameOf(b), "pl"));
      return pageOf(folder, order.findIndex((i) => idOf(i) === id));
    }
    // lista z serwera: przeglądamy jej strony tym samym zapytaniem, jakie robi widok
    const search = async (extra: Record<string, string>) => {
      for (let offset = 0; ; offset += 200) {
        const r = await fetchPage(new URLSearchParams({ scope: "all", sort, dir, limit: "200", offset: String(offset), ...extra }));
        const index = r.items.findIndex((i) => idOf(i) === id);
        if (index >= 0) return { item: r.items[index]!, index: offset + index };
        if (r.items.length === 0 || offset + r.items.length >= r.total) return null;
      }
    };
    const hit = await search(name ? { q: name } : {});
    if (!hit) return null;
    const folder = home(hit.item);
    const placed = await search({ in_folder: folder ?? "root" });
    return placed && pageOf(folder, placed.index);
  };

  const changedColumns = shownColumns(savedColumns, columns);
  const state: ListState = { query, scope, sort, dir, letter, kind, filters: Object.fromEntries(activeFilters.map((f) => [f.id, filterValues[f.id]!])), columns: changedColumns };
  const activeView = saved.views.find((v) => v.id === viewId);
  const same = (a: ListState, b: ListState) => a.query === b.query && a.scope === b.scope && a.sort === b.sort && (a.dir ?? defaultDir(a.sort)) === (b.dir ?? defaultDir(b.sort)) && a.letter === b.letter && (a.kind ?? "") === (b.kind ?? "") && sameFilters(a.filters, b.filters);
  // dawny widok bez kolumn: różnicą jest dopiero zmiana względem domyślnych
  const sameColumns = (saved: string[] | undefined) => (saved ? shownColumns(saved, columns) : shownColumns(null)).join() === changedColumns.join();
  const reference = activeView?.state ?? DEFAULT_STATE;
  const dirty = !same(reference, state) || !sameColumns(reference.columns);
  const apply = (view: SavedView<ListState> | null) => {
    const s = view?.state ?? DEFAULT_STATE;
    setQuery(s.query);
    setScope(s.scope);
    setSorting({ key: s.sort, dir: s.dir ?? defaultDir(s.sort) });
    setLetter(s.letter);
    setFilterValues(s.filters ?? {});
    setNeedle(s.query.trim());
    if (s.columns) setColumns(s.columns);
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
  const countIn = (folderId: string) => (server ? (data?.folder_counts[folderId] ?? 0) : (items ?? []).filter((i) => folderOf(i) === folderId).length) + folders.filter((f) => f.parent_id === folderId).length;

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

  const sortNames: Record<SortKey, string> = { name: t("sort.name"), updated: t("sort.updated"), created: t("audit.created") };
  useAssistantList({
    params: [
      searchParam(t, query, changed(setQuery)),
      folders.length > 0 && {
        key: "folder",
        label: t("view.param.folder"),
        value: hereId ?? "",
        set: (id: string) => navigate(folderUrl(base, id || null)),
        options: [{ value: "", label: title }, ...folders.map((f) => ({ value: f.id, label: folderPath(folders, f.id) }))],
      },
      letterParam(t, letter, letters, changed(setLetter)),
      kinds !== undefined && { key: "kind", label: t("filters.kind"), value: kind, set: changed(setKind), multi: true, options: [{ value: "", label: t("filters.kind.all") }, ...kinds.options] },
      visibility && { key: "scope", label: t("visibility.scope"), value: scope, set: changed(setScope), options: (["all", "mine", "public"] as const).map((v) => ({ value: v as string, label: t(`visibility.scope.${v}`) })) },
      { key: "sort", label: t("view.param.sort"), value: sort, set: (v: SortKey) => pickSort(v), options: SORT_KEYS.map((v) => ({ value: v as string, label: sortNames[v] })) },
      { key: "dir", label: t("view.param.dir"), value: dir, set: (v: SortDir) => (setSorting({ key: sort, dir: v }), setPage(1)), options: (["asc", "desc"] as const).map((v) => ({ value: v as string, label: t(`view.param.${v}`) })) },
      ...(toggles ?? []).map((x) => ({ key: x.id, label: x.label, value: Boolean(toggleState[x.id]), set: (on: boolean) => (setToggleState((prev) => ({ ...prev, [x.id]: on })), setPage(1)) })),
      ...(filters ?? []).map((f) => ({ key: f.id, label: f.label, value: filterValues[f.id] ?? "", set: changed((v: string) => setFilterValues((prev) => ({ ...prev, [f.id]: v }))), ...f.assistant })),
      ...pageParams(t, here_page, setPage, size, changed(setSize), PAGE_SIZES.tiles),
      ...savedViewParams(t, saved.views, viewId, apply, (name, id) => setViewId(saved.save(name, state, id).id)),
    ],
    total,
    items: pageEntries.flatMap((e) => ("item" in e ? [{ id: idOf(e.item), name: nameOf(e.item) }] : [])),
    open: `${base}/{id}`,
    // po usunięciu, przeniesieniu albo kopii zrobionej przez czat
    refresh: () => void refresh(),
    ready: listed !== null && (!server || (needle === query.trim() && loadedKey === requestKey)),
  });

  const withFolder = (to: string) => (here && mine(here) ? `${to}${to.includes("?") ? "&" : "?"}folder=${here.id}` : to);
  const actions = (
    <>
      {here && !readOnly && mine(here) && <ShareButton kind="folder" id={here.id} name={here.name} visibility={here.visibility} onChanged={reloadFolders} />}
      {here && !readOnly && mine(here) && (
        <Button variant="ghost" aria-label={t("folder.delete")} title={t("folder.delete")} onClick={() => setFolderToDelete(here)}>
          <Trash2 size={14} aria-hidden />
        </Button>
      )}
      {viewActions}
      {!readOnly && extraActions?.({ fail: setError, reload: load, withFolder })}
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
  const nothing = listed !== null && folders.length === 0 && (server ? data?.all_total === 0 && scope === "all" : listed.length === 0);

  return (
    <Page title={here?.name ?? title} crumbs={crumbs} actions={actions}>
      {header}
      {error && <Alert>{error}</Alert>}
      {listed && !nothing && (
        <>
          <FilterBar viewToggle columns={columns} extra={
            <SavedViewsMenu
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
          } search={query} onSearch={changed(setQuery)} searchLabel={searchLabel} label={t("filters.title")} active={[...(kindLabel ? [kindLabel] : []), ...activeFilters.map((f) => f.summary(filterValues[f.id]!)), ...(scope !== "all" ? [t(`visibility.scope.${scope}`)] : []), ...(sort !== "name" || dir !== "asc" ? [t(sort === "created" ? "audit.created" : sort === "updated" ? "sort.updated" : "sort.name")] : []), ...toggleOn.map((t) => t.label)]}>
            {kindsShown.length > 0 ? (
              <FilterRow label={t("filters.kind")}>
                <MultiSegmented label={t("filters.kind")} value={kind} onChange={changed(setKind)} allLabel={t("filters.kind.all")} options={kindsShown} />
              </FilterRow>
            ) : undefined}
            {visibility ? (
              <FilterRow label={t("visibility.scope")}>
                <Segmented chips label={t("visibility.scope")} value={scope} onChange={changed(setScope)} options={(["all", "mine", "public"] as const).map((v) => ({ value: v, label: t(`visibility.scope.${v}`) }))} />
              </FilterRow>
            ) : undefined}
            <FilterRow label={t("sort.label")}>
              <Segmented chips label={t("sort.label")} value={sort === "created" ? "" : sort} onChange={(v) => pickSort(v as SortKey)} options={[{ value: "name", label: t("sort.name") }, { value: "updated", label: t("sort.updated") }]} />
            </FilterRow>
            {(toggles ?? []).map((t) => (
              <FilterRow key={t.id}>
                <Switch label={t.label} checked={Boolean(toggleState[t.id])} onChange={(on) => { setToggleState((prev) => ({ ...prev, [t.id]: on })); setPage(1); }} />
              </FilterRow>
            ))}
            {(filters ?? []).map((f) => (
              <FilterRow key={f.id} label={f.label}>
                {f.control(filterValues[f.id] ?? "", changed((v: string) => setFilterValues((prev) => ({ ...prev, [f.id]: v }))), data as never)}
              </FilterRow>
            ))}
          </FilterBar>
          <AlphaBar top letters={letters} value={letter} onChange={changed(setLetter)} />
        </>
      )}
      <ProgressIndicator active={!error && (listed === null || stale)} />
      {nothing && <EmptyState icon={emptyIcon} text={readOnly && !hideEmpty ? t("folder.empty_view") : emptyText} />}
      {listed && !nothing && (
        <TileGrid label={here?.name ?? title} sort={headerSort} columns={columns}>
          {!flat && here && <Tile variant="folder" to={folderUrl(base, here.parent_id)} mark={<TileIcon icon={FolderUp} />} title={t("folder.up")} subtitle={here.parent_id ? folders.find((f) => f.id === here.parent_id)?.name : title} dnd={readOnly ? {} : { onDropItem: (d) => void move(d, here.parent_id) }} />}
          {pageEntries.map((entry) => {
            if ("item" in entry) {
              const i = entry.item;
              return (
                <SpotlightContext.Provider key={idOf(i)} value={!!pointed?.framed && pointed.id === idOf(i)}>
                  {renderTile(i, { dnd: readOnly ? {} : { item: { kind: "item", id: idOf(i) } }, reload: load, fail: setError })}
                </SpotlightContext.Provider>
              );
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
                dnd={mine(f) && !readOnly ? { item: { kind: "folder", id: f.id }, onDropItem: (d) => void move(d, f.id) } : undefined}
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
      {listed && !nothing && <Pagination top page={here_page} size={size} total={total} onPage={setPage} onSize={changed(setSize)} />}
      {!here && footer}
      <ConfirmDialog
        open={folderToDelete !== null}
        onOpenChange={(o) => !o && setFolderToDelete(null)}
        title={t("folder.delete_title")}
        message={folderToDelete ? (countIn(folderToDelete.id) === 0 ? t("folder.delete_confirm", { name: folderToDelete.name }) : t("folder.delete_confirm_moves", { name: folderToDelete.name, count: countIn(folderToDelete.id) })) : ""}
        confirmLabel={t("common.delete")}
        onConfirm={removeFolder}
      />
      {listed && !nothing && !stale && total === 0 && <EmptyState icon={SearchX} text={t("folder.none_found")} />}
    </Page>
  );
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
      else {
        await api("/folders", { method: "POST", body: { name, scope, parent_id: parent } });
        navigate(back, { replace: true });
      }
      setErrors([]);
      return true;
    } catch (e) {
      setErrors([humanMessage(e)]);
      return false;
    } finally {
      setBusy(false);
    }
  };
  useAssistantForm({ saves: !!folderId, fields: [textField("name", t("folder.name"), name, setName, { required: true })] });
  return (
    <>
      <FormPage
        title={folderId ? t("folder.edit") : t("folder.new")}
        audit={existing}
        crumbs={[{ label: title, to: base }, ...chain.map((f) => ({ label: f.name, to: folderUrl(base, f.id) }))]}
        cancelTo={back}
        onSubmit={save}
        autoSave={folderId ? (loaded ? name : null) : undefined}
        submitLabel={folderId ? undefined : t("agent.create")}
        busy={busy}
        errors={errors}
      >
        <InputField label={t("folder.name")} value={name} onChange={setName} required />
      </FormPage>
    </>
  );
}
