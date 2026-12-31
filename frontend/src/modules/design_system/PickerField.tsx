// SPDX-License-Identifier: LicenseRef-ABPM
import { ChevronDown, ChevronRight, ChevronUp, Folder, Plus, Search, X } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { Button } from "./Button";
import { useFolders, folderPath, type FolderItem } from "./folders";
import { Modal } from "./Modal";
import { ChoiceList } from "./ChoiceList";
import { ToggleList } from "./ToggleList";
import { useReadOnly } from "./readOnly";

/** Jak lista zasobów (`GET path?folder_id&q&ids&limit&offset` → `{items,total}`) wygląda w wyborze. `path` może mieć własne parametry po `?`. */
export interface PickerSource<T> {
  path: string;
  /** rodzaj folderów (drzewo w oknie); bez niego okno ma tylko listę i szukanie */
  folderScope?: string;
  toItem: (raw: T) => { id: string; label: string; detail?: string; /** dymek przy pozycji */ title?: string; folder_id?: string | null; /** route szczegółu — gdy podany, nazwa w wyborze jest odnośnikiem */ to?: string };
}

export interface PickerLocked {
  /** powód, dla którego element jest wymagany i nie można go odznaczyć */
  [id: string]: ReactNode;
}

const INLINE_MAX = 5;
const PAGE = 20;

interface Page<T> {
  items: T[];
  total: number;
}

function query(params: Record<string, string | number | undefined>): string {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== "") p.set(k, String(v));
  return p.toString();
}

/** Strona listy: trzyma wynik, pamięta nazwy wszystkich widzianych elementów (do podsumowania wyboru). */
export function usePage<T>(source: PickerSource<T>, params: Record<string, string | number | undefined>, skip: boolean, remember: (rows: T[]) => void) {
  const [page, setPage] = useState<Page<T> | null>(null);
  const [error, setError] = useState<string | null>(null);
  const key = query(params);
  useEffect(() => {
    if (skip) return;
    const ctrl = new AbortController();
    setError(null);
    api<Page<T>>(`${source.path}${source.path.includes("?") ? "&" : "?"}${key}`, { signal: ctrl.signal }).then(
      (r) => {
        setPage(r);
        remember(r.items);
      },
      (e: unknown) => {
        if ((e as Error).name !== "AbortError") setError(humanMessage(e));
      },
    );
    return () => ctrl.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [source.path, key, skip]);
  return { page, error };
}

function Pager({ offset, shown, total, onOffset }: { offset: number; shown: number; total: number; onOffset: (o: number) => void }) {
  const t = useT();
  if (total <= PAGE) return null;
  const above = offset;
  const below = Math.max(0, total - offset - shown);
  return (
    <div className="flex items-center justify-between gap-2 py-1 text-xs text-muted">
      <Button variant="ghost" disabled={above === 0} onClick={() => onOffset(Math.max(0, offset - PAGE))} aria-label={t("picker.prev", { count: Math.min(PAGE, above) })}>
        <ChevronUp size={14} aria-hidden />
        {above > 0 ? t("picker.above", { count: above }) : ""}
      </Button>
      <span>{t("picker.range", { from: offset + 1, to: offset + shown, total })}</span>
      <Button variant="ghost" disabled={below === 0} onClick={() => onOffset(offset + PAGE)} aria-label={t("picker.next", { count: Math.min(PAGE, below) })}>
        <ChevronDown size={14} aria-hidden />
        {below > 0 ? t("picker.below", { count: below }) : ""}
      </Button>
    </div>
  );
}

/** Jak narysować stronę wyników (przełączniki, rozwijane wiersze…); `showPath` = wyniki szukania z folderem. */
export type RenderRows<T> = (rows: T[], opts: { showPath: boolean; folders: FolderItem[] }) => ReactNode;

interface TreeCtx<T> {
  source: PickerSource<T>;
  folders: FolderItem[];
  render: RenderRows<T>;
  remember: (rows: T[]) => void;
}

/** Gałąź drzewa: elementy folderu (strona po stronie) + podfoldery rozwijane na żądanie. */
function Branch<T>({ ctx, folderId, depth }: { ctx: TreeCtx<T>; folderId: string; depth: number }) {
  const t = useT();
  const [offset, setOffset] = useState(0);
  const { page, error } = usePage(ctx.source, { folder_id: folderId, limit: PAGE, offset }, false, ctx.remember);
  const subfolders = ctx.folders.filter((f) => (folderId === "root" ? f.parent_id === null : f.parent_id === folderId));
  return (
    <div className={depth > 0 ? "ml-4 border-l border-border pl-3" : undefined}>
      {subfolders.map((f) => <FolderNode key={f.id} ctx={ctx} folder={f} depth={depth + 1} />)}
      {error && <p className="text-xs text-danger">{error}</p>}
      {page === null && !error && <p className="py-1 text-xs text-muted">{t("common.loading")}</p>}
      {page && page.items.length === 0 && subfolders.length === 0 && <p className="py-1 text-xs text-muted">{t("picker.empty_folder")}</p>}
      {page && ctx.render(page.items, { showPath: false, folders: ctx.folders })}
      {page && <Pager offset={offset} shown={page.items.length} total={page.total} onOffset={setOffset} />}
    </div>
  );
}

function FolderNode<T>({ ctx, folder, depth }: { ctx: TreeCtx<T>; folder: FolderItem; depth: number }) {
  const [open, setOpen] = useState(false);
  return (
    <div>
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className="flex w-full items-center gap-1.5 rounded-md px-1 py-1.5 text-left text-sm hover:bg-raised">
        {open ? <ChevronDown size={14} aria-hidden /> : <ChevronRight size={14} aria-hidden />}
        <Folder size={14} aria-hidden className="text-muted" />
        <span className="truncate">{folder.name}</span>
      </button>
      {open && <Branch ctx={ctx} folderId={folder.id} depth={depth} />}
    </div>
  );
}

export function toggleRows<T>(source: PickerSource<T>, selected: Set<string>, locked: PickerLocked, toggle: (id: string, on: boolean) => void): RenderRows<T> {
  return (rows, { showPath, folders }) => (
    <ToggleList
      label={source.path}
      items={rows.map((r) => {
        const i = source.toItem(r);
        return {
          key: i.id,
          label: i.label,
          detail: showPath && i.folder_id ? [folderPath(folders, i.folder_id), i.detail].filter(Boolean).join(" · ") : i.detail,
          checked: selected.has(i.id) || i.id in locked,
          disabled: i.id in locked,
          badge: locked[i.id],
          to: i.to,
        };
      })}
      onToggle={toggle}
    />
  );
}

/** Wyniki szukania po nazwie w całym zasobie (bez drzewa), strona po stronie. */
function SearchResults<T>({ ctx, q }: { ctx: TreeCtx<T>; q: string }) {
  const t = useT();
  const [offset, setOffset] = useState(0);
  useEffect(() => setOffset(0), [q]);
  const { page, error } = usePage(ctx.source, { q, limit: PAGE, offset }, false, ctx.remember);
  return (
    <div>
      {error && <p className="text-xs text-danger">{error}</p>}
      {page && page.items.length === 0 && <p className="py-1 text-sm text-muted">{t("picker.no_results")}</p>}
      {page && ctx.render(page.items, { showPath: true, folders: ctx.folders })}
      {page && <Pager offset={offset} shown={page.items.length} total={page.total} onOffset={setOffset} />}
    </div>
  );
}

/** Zawartość okna wyboru: szukanie po nazwie albo drzewo folderów (leniwie, stronami). */
export function PickerBody<T>({ source, render, remember }: { source: PickerSource<T>; render: RenderRows<T>; remember?: (rows: T[]) => void }) {
  const t = useT();
  const [q, setQ] = useState("");
  const [debounced, setDebounced] = useState("");
  useEffect(() => {
    const h = setTimeout(() => setDebounced(q.trim()), 250);
    return () => clearTimeout(h);
  }, [q]);
  const { folders } = useFolders(source.folderScope ?? "none");
  const ctx: TreeCtx<T> = { source, folders: source.folderScope ? folders : [], render, remember: remember ?? (() => undefined) };
  return (
    <div className="space-y-3">
      <label className="flex items-center gap-2 rounded-md border border-border px-2 py-1.5">
        <Search size={14} aria-hidden className="text-muted" />
        <input aria-label={t("picker.search")} placeholder={t("picker.search")} value={q} onChange={(e) => setQ(e.target.value)} className="min-w-0 flex-1 bg-transparent text-sm outline-none" />
      </label>
      {debounced ? <SearchResults ctx={ctx} q={debounced} /> : <Branch ctx={ctx} folderId="root" depth={0} />}
    </div>
  );
}

/** Okno przeglądania biblioteki: szukanie po nazwie albo drzewo folderów (leniwie, stronami). */
export function PickerDialog<T>({ open, onOpenChange, title, source, render, remember }: { open: boolean; onOpenChange: (o: boolean) => void; title: string; source: PickerSource<T>; render: RenderRows<T>; remember?: (rows: T[]) => void }) {
  return (
    <Modal open={open} onOpenChange={onOpenChange} title={title}>
      <PickerBody source={source} render={render} remember={remember} />
    </Modal>
  );
}

/** Pierwsza strona zasobu: czy mieści się w widoku w miejscu (≤ 10) i jej elementy. */
export function useProbe<T>(source: PickerSource<T>, remember: (rows: T[]) => void) {
  const { page, error } = usePage(source, { limit: INLINE_MAX + 1 }, false, remember);
  return { page, error, many: (page?.total ?? 0) > INLINE_MAX };
}

/**
 * Wybór wielu elementów z biblioteki, która może urosnąć: do 10 elementów — przełączniki w miejscu;
 * więcej — podsumowanie wyboru + okno z drzewem folderów (leniwie, stronami) i szukaniem po nazwie.
 */
export function PickerField<T>({
  label,
  source,
  value,
  onChange,
  locked = {},
  empty,
  addLabel,
  modalOnly,
}: {
  label: string;
  source: PickerSource<T>;
  value: string[];
  onChange: (ids: string[]) => void;
  locked?: PickerLocked;
  empty: ReactNode;
  addLabel: string;
  /** zawsze okno wyboru, także przy kilku elementach (np. użytkownicy: będzie ich przybywać) */
  modalOnly?: boolean;
}) {
  const t = useT();
  const names = useRef(new Map<string, string>());
  const links = useRef(new Map<string, string>());
  const [, bump] = useState(0);
  const remember = useCallback(
    (rows: T[]) => {
      for (const r of rows) {
        const i = source.toItem(r);
        names.current.set(i.id, i.label);
        if (i.to) links.current.set(i.id, i.to);
      }
      bump((n) => n + 1);
    },
    [source],
  );
  const probe = useProbe(source, remember);
  const many = modalOnly || probe.many;
  const missing = value.filter((id) => !names.current.has(id)).join(",");
  usePage(source, { ids: missing, limit: 200 }, !many || !missing, remember);
  const [open, setOpen] = useState(false);
  const readOnly = useReadOnly();
  const selected = useMemo(() => new Set(value), [value]);
  const toggle = (id: string, on: boolean) => onChange(on ? [...value.filter((x) => x !== id), id] : value.filter((x) => x !== id));
  const render = toggleRows(source, selected, locked, toggle);

  if (probe.page && probe.page.total === 0) return <>{empty}</>;
  if (!probe.page) return <p className="text-sm text-muted">{probe.error ?? t("common.loading")}</p>;
  if (!many) return <>{render(probe.page.items, { showPath: false, folders: [] })}</>;

  const chosen = [...new Set([...Object.keys(locked), ...value])];
  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs text-muted">{t("picker.chosen", { count: chosen.length })}</span>
        {!readOnly && (
          <Button onClick={() => setOpen(true)}>
            <Plus size={14} aria-hidden />
            {addLabel}
          </Button>
        )}
      </div>
      {chosen.length > 0 && (
        <ul aria-label={label} className="divide-y divide-border">
          {chosen.map((id) => {
            const to = links.current.get(id);
            return (
              <li key={id} className="flex items-center gap-2 py-1.5 text-sm">
                {to ? (
                  <Link to={to} className="min-w-0 flex-1 break-words link">
                    {names.current.get(id) ?? id}
                  </Link>
                ) : (
                  <span className="min-w-0 flex-1 break-words">{names.current.get(id) ?? id}</span>
                )}
                {id in locked ? (
                  locked[id]
                ) : readOnly ? null : (
                  <button type="button" aria-label={t("picker.remove", { name: names.current.get(id) ?? id })} onClick={() => toggle(id, false)} className="grid h-6 w-6 place-items-center rounded-md text-muted hover:bg-raised hover:text-text">
                    <X size={14} aria-hidden />
                  </button>
                )}
              </li>
            );
          })}
        </ul>
      )}
      <PickerDialog open={open} onOpenChange={setOpen} title={label} source={source} render={render} remember={remember} />
    </div>
  );
}

/**
 * Jednokrotny wybór z biblioteki, która może urosnąć (np. obiekt w kroku procesu): do 5 elementów lista w miejscu,
 * więcej: przycisk z bieżącą wartością i okno z drzewem folderów oraz szukaniem po nazwie.
 */
export function PickerChoiceField<T>({ label, source, value, onChange, currentLabel, empty, modalOnly, labelHidden, noneLabel }: { label: string; source: PickerSource<T>; value: string | null; onChange: (id: string) => void; currentLabel?: string; empty?: ReactNode; /** zawsze okno wyboru z widoczną etykietą, także przy kilku elementach */ modalOnly?: boolean; /** etykieta tylko dla czytników, gdy pole jest w karcie o tym samym tytule */ labelHidden?: boolean; /** napis przycisku, gdy nic nie wybrano */ noneLabel?: string }) {
  const t = useT();
  const names = useRef(new Map<string, string>());
  const [, bump] = useState(0);
  const remember = useCallback(
    (rows: T[]) => {
      for (const r of rows) {
        const i = source.toItem(r);
        names.current.set(i.id, i.label);
      }
      bump((n) => n + 1);
    },
    [source],
  );
  const probe = useProbe(source, remember);
  const [open, setOpen] = useState(false);
  const render: RenderRows<T> = (rows, { showPath, folders }) => (
    <ChoiceList
      label={label}
      value={value}
      choices={rows.map((r) => {
        const i = source.toItem(r);
        return { value: i.id, label: i.label, title: i.title, detail: showPath && i.folder_id ? [folderPath(folders, i.folder_id), i.detail].filter(Boolean).join(" · ") : i.detail };
      })}
      onChange={(id) => {
        onChange(id);
        setOpen(false);
      }}
    />
  );
  if (probe.page && probe.page.total === 0) return <>{empty ?? null}</>;
  if (!probe.page) return <p className="text-sm text-muted">{probe.error ?? t("common.loading")}</p>;
  if (!probe.many && !modalOnly) return <>{render(probe.page.items, { showPath: false, folders: [] })}</>;
  const shown = (value && (names.current.get(value) ?? currentLabel)) || null;
  return (
    <div className="space-y-1">
      {modalOnly && <span className={labelHidden ? "sr-only" : "block text-sm text-muted"}>{label}</span>}
      <Button aria-label={`${t("choice.choose")}: ${label}`} onClick={() => setOpen(true)} className="h-auto max-w-full justify-start text-left">
        <Search size={14} aria-hidden className="shrink-0" />
        <span className="min-w-0 whitespace-normal break-words">{shown ?? noneLabel ?? t("choice.none")}</span>
      </Button>
      <PickerDialog open={open} onOpenChange={setOpen} title={label} source={source} render={render} remember={remember} />
    </div>
  );
}
