// SPDX-License-Identifier: LicenseRef-ABPM
import { ArrowDown, ArrowRight, ArrowUp, ArrowUpDown, Pencil, PencilLine, type LucideIcon } from "lucide-react";
import { createContext, Fragment, useCallback, useContext, useEffect, useMemo, useState, type DragEvent, type MouseEvent, type ReactNode } from "react";
import { Link, useNavigate } from "react-router-dom";
import { cn } from "@/shared/cn";
import { useLocalized } from "@/shared/fieldTranslations";
import { useT } from "@/shared/i18n";
import { AuthorLine, type AuditInfo } from "./AuthorLine";
import { Button, LinkButton } from "./Button";
import { useElementIcon, type IconOwner } from "./elementIcons";
import { MainActionContext, type MainAction } from "./mainAction";
import { shownColumns, useListColumns, useListView, type ListView } from "./listState";
import type { VersionState } from "./VersionKit";

/** Sposób pokazania bieżącej listy; kafelki i ich ikony czytają go z najbliższego `TileGrid`. */
const ViewContext = createContext<ListView>("tiles");
/** Element wskazany na liście (krok „Prezentuj”): kafelek albo wiersz pod tym kontekstem dostaje obramowanie. */
export const SpotlightContext = createContext(false);
/** Widoczne kolumny tabeli w kolejności (bez nazwy i akcji, te są zawsze). */
const ColumnsContext = createContext<string[]>([]);

/** Dodatkowa kolumna tabeli danej listy (np. model agenta). Wartość komórki daje `Tile` w `cells`. */
export interface TableColumn {
  id: string;
  label: string;
}

const day = (iso?: string) => (iso ? new Date(iso).toLocaleDateString("pl-PL") : "");
const who = (p: { name: string } | null | undefined, iso?: string) => [p?.name, day(iso)].filter(Boolean).join(", ");

/** Sortowanie listy z nagłówków tabeli: `keys` — kolumny, po których można sortować; `onSort` dostaje klucz klikniętej kolumny. */
export interface TableSort {
  keys: string[];
  key: string;
  dir: "asc" | "desc";
  onSort: (key: string) => void;
}

/**
 * Lista elementów jako siatka kafelków (każda zakładka tak samo): w wierszu kafelki mają równą wysokość.
 * Gdy użytkownik wybrał widok tabeli (przełącznik w pasku szukania), ta sama lista jest tabelą: każdy `Tile`
 * staje się wierszem (nazwa, opis, informacje, twórca, edytujący, akcje), foldery tylko z nazwą.
 */
export function TileGrid({ label, children, sort, columns, without }: { /** kolumny podstawowe, które dla tej listy nic nie znaczą (np. „Utworzył”) */ without?: string[]; label: string; children: ReactNode; sort?: TableSort; /** dodatkowe kolumny tej listy, domyślnie ukryte */ columns?: TableColumn[] }) {
  const [view] = useListView();
  const [savedColumns] = useListColumns();
  const t = useT();
  const shown = shownColumns(savedColumns, columns).filter((id) => !without?.includes(id));
  const titles: Record<string, string> = { description: t("list.col.description"), info: t("list.col.info"), created: t("audit.created"), updated: t("audit.updated") };
  for (const c of columns ?? []) titles[c.id] = c.label;
  if (view === "table") {
    const th = "px-3 py-2 text-left text-xs font-medium uppercase tracking-wide text-muted";
    // nagłówek kolumny, po której można sortować: kliknięcie sortuje rosnąco, ponowne odwraca kierunek
    const head = (key: string, text: string) => {
      if (!sort?.keys.includes(key)) return <th scope="col" className={th}>{text}</th>;
      const on = sort.key === key;
      const Arrow = !on ? ArrowUpDown : sort.dir === "asc" ? ArrowUp : ArrowDown;
      return (
        <th scope="col" className={th} aria-sort={on ? (sort.dir === "asc" ? "ascending" : "descending") : "none"}>
          <button type="button" onClick={() => sort.onSort(key)} className={cn("flex items-center gap-1 uppercase tracking-wide hover:text-text", on && "text-text")}>
            {text}
            <Arrow size={12} aria-hidden className={cn(!on && "opacity-50")} />
          </button>
        </th>
      );
    };
    return (
      <ViewContext.Provider value="table">
        <ColumnsContext.Provider value={shown}>
        <div className="overflow-hidden rounded-xl border border-border bg-surface">
          <table aria-label={label} className="block w-full border-collapse text-sm sm:table">
            <thead className="hidden border-b border-border bg-raised sm:table-header-group">
              <tr>
                {head("name", t("list.col.name"))}
                {shown.map((id) => (
                  <Fragment key={id}>{head(id, titles[id] ?? id)}</Fragment>
                ))}
                {/* główna akcja i reszta akcji: dwie wąskie kolumny obok siebie, żeby każda stała w pionie w jednej linii */}
                <th scope="col" colSpan={2} className={th}><span className="sr-only">{t("list.col.actions")}</span></th>
              </tr>
            </thead>
            <tbody className="block sm:table-row-group">{children}</tbody>
          </table>
        </div>
        </ColumnsContext.Provider>
      </ViewContext.Provider>
    );
  }
  return (
    <ViewContext.Provider value="tiles">
      <ul aria-label={label} className="grid grid-cols-[repeat(auto-fill,minmax(min(25.5rem,100%),1fr))] gap-[1.125rem]">
        {children}
      </ul>
    </ViewContext.Provider>
  );
}

/** Przycisk głównej akcji elementu: sama ikona w kolorze akcentu, napis w dostępnej nazwie i podpowiedzi. */
function MainButton({ main, className, size }: { main: MainAction; className: string; size: number }) {
  const { text, name, icon: Icon, to, onClick, disabled, title } = main;
  const label = main.label ?? (name ? `${text}: ${name}` : text);
  const look = cn("shrink-0 p-0", className);
  const body = <Icon size={size} aria-hidden />;
  return to && !disabled ? (
    <LinkButton to={to} variant="primary" draggable={false} className={look} aria-label={label} title={title ?? label}>
      {body}
    </LinkButton>
  ) : (
    <Button variant="primary" className={look} aria-label={label} title={title ?? label} disabled={disabled} onClick={onClick}>
      {body}
    </Button>
  );
}

/** Ikona kafelka, ten sam rozmiar co awatar agenta (w tabeli mała). `of`: element z własną ikoną (obraz, nieco większy od ikony domyślnej). */
export function TileIcon({ icon: Icon, of }: { icon: LucideIcon; of?: IconOwner }) {
  const url = useElementIcon(of);
  const table = useContext(ViewContext) === "table";
  if (url) return <img src={url} alt="" className={cn("shrink-0 object-cover bg-accent/10", table ? "h-7 w-7 rounded-md" : "h-[4.5rem] w-[4.5rem] rounded-xl")} />;
  return (
    <span className={cn("grid shrink-0 place-items-center bg-accent/10 text-accent", table ? "h-7 w-7 rounded-md" : "h-[3.75rem] w-[3.75rem] rounded-xl")}>
      <Icon size={table ? 16 : 30} aria-hidden />
    </span>
  );
}

/** Element przeciągany między kafelkami (np. agent albo folder) — przenoszenie do folderu. */
export interface DragItem {
  kind: string;
  id: string;
}
export const DRAG_TYPE = "application/x-abpm-item";

/** Przeciąganie kafelków: ``item`` — co ten kafelek niesie; ``onDropItem`` — kafelek przyjmuje upuszczone elementy. */
export interface TileDnd {
  item?: DragItem;
  onDropItem?: (item: DragItem) => void;
}

/**
 * Kafelek: znak (ikona/awatar), nazwa, podtytuł, metadane na dole.
 * Wysokość jest tylko minimalna: metadane i podpisy autorów zawijają się i rozpychają kafelek, nigdy nie są ucinane.
 * Przyciski akcji mają własny pas u góry, treść zajmuje całą szerokość.
 * Wielokropek dostaje jedynie bardzo długi podtytuł (ponad 6 linii, pełna treść w `title`).
 * `variant="folder"` — kafelek folderu: kreskowana ramka i tło płycej szare, żeby na pierwszy rzut oka
 * odróżniał się od elementów (AGENT-COMMON §7: katalog bez wyjaśnień).
 * `version` (element z publikacją): nieopublikowany ma kreskowany cały kafelek, opublikowany ze zmianami w szkicu
 * tylko górny pas, w obu przypadkach z plakietką. Opublikowany bez zmian dostaje numer wersji w metadanych.
 */
export function Tile({ to, mark, title, subtitle: rawSubtitle, subtitleRef, meta, action, dnd, audit, variant = "item", markTop = false, version, metaStacked = false, cells, main: ownMain }: { to: string; mark: ReactNode; title: ReactNode; subtitle?: string; /** odnośnik tłumaczenia opisu (`page:<id>:description`): opis w języku widoku */ subtitleRef?: string; meta?: ReactNode[]; action?: ReactNode; dnd?: TileDnd; /** twórca i edytujący: dwa wiersze pod metadanymi */ audit?: AuditInfo; /** wygląd kafelka: element (domyślnie) albo folder */ variant?: "item" | "folder"; /** ikona w osobnym wierszu u góry; nazwa i opis na pełnej szerokości */ markTop?: boolean; /** stan publikacji elementu */ version?: VersionState; /** każda pozycja metadanych w osobnym wierszu (zamiast jednej zawijanej linii) */ metaStacked?: boolean; /** wartości dodatkowych kolumn tabeli (`TileGrid columns`) */ cells?: Record<string, ReactNode>; /** główna akcja elementu (prawy dolny róg kafelka, pierwsza kolumna tabeli); bez niej „Edytuj” z `TileActions` albo, przy kafelku z innymi akcjami, „Otwórz” */ main?: MainAction }) {
  const t = useT();
  const subtitle = useLocalized(subtitleRef, rawSubtitle ?? "") || rawSubtitle;
  const [over, setOver] = useState(false);
  const publication = !version ? null : version.published_version === null ? "unpublished" : version.has_unpublished_changes ? "draft" : "clean";
  const marked = publication === "unpublished" || publication === "draft";
  const items = publication === "clean" ? [...(meta ?? []), `v${version?.published_version}`] : (meta ?? []);
  const onDragStart = (e: DragEvent) => {
    if (!dnd?.item) return;
    e.dataTransfer.setData(DRAG_TYPE, JSON.stringify(dnd.item));
    e.dataTransfer.effectAllowed = "move";
  };
  const onDragOver = (e: DragEvent) => {
    if (!dnd?.onDropItem) return;
    e.preventDefault();
    setOver(true);
  };
  const onDrop = (e: DragEvent) => {
    setOver(false);
    if (!dnd?.onDropItem) return;
    e.preventDefault();
    try {
      const item = JSON.parse(e.dataTransfer.getData(DRAG_TYPE)) as DragItem;
      if (item.id !== dnd.item?.id) dnd.onDropItem(item);
    } catch {
      /* upuszczono coś, co nie jest elementem XBPM */
    }
  };
  const table = useContext(ViewContext) === "table";
  const columns = useContext(ColumnsContext);
  const lit = useContext(SpotlightContext);
  const [node, setNode] = useState<HTMLElement | null>(null);
  useEffect(() => {
    if (lit) node?.scrollIntoView?.({ block: "center", behavior: "smooth" });
  }, [lit, node]);
  const navigate = useNavigate();
  // `TileActions` z kafelka zgłasza tu edycję: to domyślna główna akcja, także w dodatkach
  const [edit, setEdit] = useState<{ to: string; name: string } | null>(null);
  const register = useCallback((to: string, name: string) => setEdit((now) => (now?.to === to && now.name === name ? now : { to, name })), []);
  const mainContext = useMemo(() => ({ to: ownMain?.to, own: !!ownMain, register }), [ownMain, register]);
  const main: MainAction | null =
    variant === "folder"
      ? null
      : (ownMain ?? (edit ? { text: t("common.edit"), name: edit.name, icon: Pencil, to: edit.to } : action ? { text: t("common.open"), name: typeof title === "string" ? title : undefined, icon: ArrowRight, to } : null));
  const actions = action && <MainActionContext.Provider value={mainContext}>{action}</MainActionContext.Provider>;
  if (table) {
    const folder = variant === "folder";
    // na wąskim ekranie wiersz jest kartą: komórki jedna pod drugą, puste znikają
    const cell = "block px-3 py-1 align-middle empty:hidden sm:table-cell sm:py-2 sm:empty:table-cell";
    const open = (e: MouseEvent) => {
      if ((e.target as HTMLElement).closest("a,button,input,[role=dialog]")) return;
      navigate(to);
    };
    return (
      <tr
        ref={setNode}
        data-spotlight={lit || undefined}
        className={cn("flex cursor-pointer flex-col border-b border-border py-1 last:border-0 hover:bg-raised sm:table-row sm:py-0", folder && "bg-raised/40", publication === "unpublished" && "border-dashed")}
        draggable={!!dnd?.item}
        onDragStart={onDragStart}
        onDragOver={onDragOver}
        onDragLeave={() => setOver(false)}
        onDrop={onDrop}
        onClick={open}
      >
        <td className={cn(cell, "min-w-0", over && "bg-accent/10 ring-2 ring-inset ring-accent/40")}>
          <Link to={to} draggable={false} className="flex items-center gap-3 font-medium hover:text-accent">
            {mark}
            <span className="min-w-0 break-words">{title}</span>
            {marked && (
              <span className="flex shrink-0 items-center gap-1 rounded-full border border-warning/60 px-2 py-0.5 text-xs font-medium text-warning">
                <PencilLine size={12} aria-hidden />
                {publication === "unpublished" ? t("version.tile.unpublished") : `v${version?.published_version} · ${t("version.tile.draft")}`}
              </span>
            )}
          </Link>
        </td>
        {columns.map((id) => {
          if (id === "description")
            return (
              <td key={id} className={cn(cell, "max-w-[22rem] text-muted")} title={folder ? undefined : subtitle}>
                {!folder && <span className="line-clamp-2 break-words">{subtitle}</span>}
              </td>
            );
          if (id === "info")
            return (
              <td key={id} className={cn(cell, "text-muted")}>
                {!folder && items.length > 0 && (
                  <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
                    {items.map((m, i) => (
                      <span key={i} className="flex min-w-0 items-center gap-1.5 break-words">
                        {m}
                      </span>
                    ))}
                  </span>
                )}
              </td>
            );
          if (id === "created" || id === "updated")
            return (
              <td key={id} className={cn(cell, "text-xs text-muted")}>
                {!folder && audit?.created_at ? (id === "created" ? who(audit.created_by, audit.created_at) : who(audit.updated_by, audit.updated_at)) : ""}
              </td>
            );
          return (
            <td key={id} className={cn(cell, "break-words text-muted")}>
              {folder ? "" : cells?.[id]}
            </td>
          );
        })}
        <td className={cn(cell, "sm:w-px sm:pr-0")}>{main && <MainButton main={main} className="h-8 w-9 rounded-md" size={17} />}</td>
        <td className={cn(cell, "whitespace-nowrap sm:w-px sm:pl-1.5")}>{actions}</td>
      </tr>
    );
  }
  return (
    <li ref={setNode} data-spotlight={lit || undefined} className="relative flex flex-col rounded-xl" draggable={!!dnd?.item} onDragStart={onDragStart} onDragOver={onDragOver} onDragLeave={() => setOver(false)} onDrop={onDrop}>
      <Link to={to} draggable={false} className={cn("relative flex flex-1 flex-col rounded-xl border p-6 transition-colors hover:border-accent/60", variant === "folder" ? "border-dashed bg-raised" : "border-border bg-surface", audit?.created_at ? "min-h-[19.5rem]" : "min-h-[16.5rem]", (action || marked) && "pt-12", publication === "unpublished" && "tile-unpublished border-dashed !border-warning/50", publication === "draft" && "tile-draft", over && "!border-accent bg-accent/5 ring-2 ring-accent/40")}>
        <span className={cn("flex min-w-0 gap-[1.125rem]", markTop ? "flex-col" : "items-start")}>
          {mark}
          <span className={cn("min-w-0", markTop ? "w-full" : "flex-1")}>
            <span className="block break-words text-xl font-medium leading-snug">{title}</span>
            <span className="line-clamp-6 break-words text-sm text-muted" title={subtitle}>{subtitle || " "}</span>
          </span>
        </span>
        {items.length > 0 && (
          <span className={cn("mt-auto flex min-h-[3rem] py-2 text-sm text-muted", metaStacked ? "flex-col items-start justify-center gap-y-1" : "flex-wrap content-center items-center gap-x-4 gap-y-1")}>
            {items.map((m, i) => (
              <span key={i} className="flex min-w-0 max-w-full items-center gap-1.5 break-words">
                {m}
              </span>
            ))}
          </span>
        )}
        {audit?.created_at ? (
          <>
            {items.length === 0 && <span className="flex-1" />}
            {/* prawa strona paska autorów to miejsce na przycisk głównej akcji (leży nad odnośnikiem) */}
            <AuthorLine audit={audit} className={main ? "pr-10" : undefined} />
          </>
        ) : (
          main && <span className={cn("block h-5 shrink-0", items.length === 0 && "mt-auto")} />
        )}
        {marked && (
          <span className="absolute left-3 top-3 flex items-center gap-1.5 rounded-full border border-warning/60 bg-surface px-2.5 py-0.5 text-xs font-medium text-warning">
            <PencilLine size={12} aria-hidden />
            {publication === "unpublished" ? t("version.tile.unpublished") : `v${version?.published_version} · ${t("version.tile.draft")}`}
          </span>
        )}
      </Link>
      {action && <span className="absolute right-2.5 top-2.5">{actions}</span>}
      {/* zakładka w prawym dolnym rogu kafelka, część karty; delikatna, wypełnia się dopiero po najechaniu */}
      {main && <MainButton main={main} className="absolute bottom-0 right-0 h-11 w-14 rounded-br-xl rounded-tl-2xl border-l border-t border-accent/25 bg-accent/10 text-accent shadow-none hover:bg-accent hover:text-bg" size={19} />}
    </li>
  );
}
