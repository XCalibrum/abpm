// SPDX-License-Identifier: LicenseRef-ABPM
import { Bookmark, BookmarkPlus, ChevronLeft, ChevronRight, Save, Trash2 } from "lucide-react";
import { useState, type ReactNode } from "react";
import { letterParam, pageParams, savedViewParams, searchParam, type ListParam } from "@/shared/assistantList";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import { Button } from "./Button";
import { HeaderLetters, HeaderPager } from "./HeaderPager";
import { Popover } from "./Popover";
import { letterCounts, matchesLetter, pageCount, pageSlice, pageWindow, PAGE_SIZES, usePageSize, type ListKind, useSavedViews, type SavedView } from "./listState";
import { Segmented } from "./Segmented";
import { useFilterState } from "@/shared/filterState";

/** Strony listy: numery z przerwami, poprzednia i następna, zakres i liczba pozycji na stronie. Przy jednej małej stronie znika. */
export function Pagination({ page, size, total, onPage, onSize, label, kind = "tiles", top = false }: { /** strony listy głównej ekranu: w nagłówku, po lewej od akcji */ top?: boolean; kind?: ListKind; page: number; size: number; total: number; onPage: (p: number) => void; onSize: (s: number) => void; label?: string }) {
  const t = useT();
  const sizes = PAGE_SIZES[kind];
  if (total <= sizes[0]!) return null;
  const pages = pageCount(total, size);
  const here = Math.min(page, pages);
  const nav = (
    <nav aria-label={label ?? t("list.page.label")} className="flex flex-wrap items-center justify-between gap-3 text-sm">
      <span className="text-muted">{t("list.page.range", { from: (here - 1) * size + 1, to: Math.min(here * size, total), total })}</span>
      <div className="flex flex-wrap items-center gap-1">
        <Button variant="ghost" aria-label={t("list.page.prev")} disabled={here <= 1} onClick={() => onPage(here - 1)}>
          <ChevronLeft size={14} aria-hidden />
        </Button>
        {pageWindow(here, pages).map((p, i) =>
          p === null ? (
            <span key={`gap${i}`} aria-hidden className="px-1 text-muted">
              …
            </span>
          ) : (
            <button
              key={p}
              type="button"
              aria-current={p === here ? "page" : undefined}
              aria-label={t("list.page.go", { page: p })}
              onClick={() => onPage(p)}
              className={cn("min-w-8 rounded-md px-2 py-1 text-sm", p === here ? "bg-accent/20 font-medium text-accent" : "text-muted hover:bg-raised hover:text-text")}
            >
              {p}
            </button>
          ),
        )}
        <Button variant="ghost" aria-label={t("list.page.next")} disabled={here >= pages} onClick={() => onPage(here + 1)}>
          <ChevronRight size={14} aria-hidden />
        </Button>
      </div>
      <Segmented<string> label={t("list.page.size")} value={String(size)} onChange={(s) => onSize(Number(s))} options={sizes.map((s) => ({ value: String(s), label: String(s) }))} />
    </nav>
  );
  return top ? <HeaderPager>{nav}</HeaderPager> : nav;
}

/** Pasek liter: „Wszystkie” i litery, na które zaczynają się nazwy (z liczbą pozycji w podpowiedzi). */
export function AlphaBar({ letters, value, onChange, top = false }: { /** litery listy głównej ekranu: w nagłówku, wyrównane do lewej */ top?: boolean; letters: [string, number][]; value: string; onChange: (letter: string) => void }) {
  const t = useT();
  if (letters.length < 2 && !value) return null;
  const item = "min-w-7 rounded-md px-1.5 py-0.5 text-center text-sm";
  const bar = (
    <div role="group" aria-label={t("list.alpha")} className="flex flex-wrap items-center gap-0.5">
      <button type="button" aria-pressed={value === ""} onClick={() => onChange("")} className={cn(item, "px-2.5", value === "" ? "bg-accent/20 font-medium text-accent" : "text-muted hover:bg-raised hover:text-text")}>
        {t("list.alpha.all")}
      </button>
      {letters.map(([l, n]) => (
        <button key={l} type="button" aria-pressed={value === l} title={t("list.alpha.count", { count: n })} onClick={() => onChange(value === l ? "" : l)} className={cn(item, value === l ? "bg-accent/20 font-medium text-accent" : "text-muted hover:bg-raised hover:text-text")}>
          {l}
        </button>
      ))}
    </div>
  );
  return top ? <HeaderLetters>{bar}</HeaderLetters> : bar;
}

/**
 * Własne widoki listy jako menu przy filtrach: „Wszystkie” i zapisane (kliknięcie stosuje ustawienia), usuwanie oraz
 * zapis bieżących ustawień. `dirty` — ustawienia różnią się od aktywnego widoku (albo nie ma widoku, a coś jest
 * ustawione). Przycisk widać tylko wtedy, gdy są zapisane widoki albo jest co zapisać.
 */
export function SavedViewsMenu<S>({ views, activeId, dirty, onApply, onSave, onRemove }: { views: SavedView<S>[]; activeId: string; dirty: boolean; onApply: (view: SavedView<S> | null) => void; onSave: (name: string, id?: string) => void; onRemove: (id: string) => void }) {
  const t = useT();
  const [name, setName] = useState("");
  const active = views.find((v) => v.id === activeId);
  if (views.length === 0 && !dirty) return null;
  const Icon = views.length === 0 ? BookmarkPlus : Bookmark;
  const item = (on: boolean) => cn("min-w-0 flex-1 break-words rounded-md px-2 py-1 text-left", on ? "bg-accent/20 font-medium" : "hover:bg-raised");
  return (
    <Popover
      label={views.length === 0 ? t("list.view.save_as") : active ? `${t("list.view.label")}: ${active.name}` : t("list.view.label")}
      className={cn(active && "border-accent/60 text-accent")}
      trigger={
        <>
          <Icon size={14} aria-hidden className="shrink-0" />
          {active && <span className="hidden max-w-32 truncate sm:inline">{active.name}</span>}
          {dirty && views.length > 0 && <span aria-hidden className="h-1.5 w-1.5 shrink-0 rounded-full bg-warning" />}
        </>
      }
    >
      {(close) => (
        <>
          {views.length > 0 && (
            <ul aria-label={t("list.view.label")} className="max-h-60 space-y-0.5 overflow-y-auto overflow-x-hidden">
              <li className="flex">
                <button type="button" aria-current={!active || undefined} className={item(!active)} onClick={() => (onApply(null), close())}>
                  {t("list.view.all")}
                </button>
              </li>
              {views.map((v) => (
                <li key={v.id} className="flex items-center gap-1">
                  <button type="button" aria-current={v.id === activeId || undefined} className={item(v.id === activeId)} onClick={() => (onApply(v), close())}>
                    {v.name}
                  </button>
                  <Button variant="ghost" className="h-7 w-7 shrink-0 p-0" aria-label={`${t("list.view.delete")}: ${v.name}`} title={t("list.view.delete")} onClick={() => onRemove(v.id)}>
                    <Trash2 size={14} aria-hidden />
                  </Button>
                </li>
              ))}
            </ul>
          )}
          {active && dirty && (
            <Button variant="ghost" onClick={() => (onSave(active.name, active.id), close())}>
              <Save size={14} aria-hidden />
              {t("list.view.update")}
            </Button>
          )}
          {dirty && (
            <form
              className={cn("space-y-1.5", views.length > 0 && "border-t border-border pt-2")}
              onSubmit={(e) => {
                e.preventDefault();
                if (!name.trim()) return;
                onSave(name);
                setName("");
                close();
              }}
            >
              <label className="block space-y-1">
                <span className="text-muted">{t("list.view.save_as")}</span>
                <input value={name} onChange={(e) => setName(e.target.value)} aria-label={t("list.view.name")} placeholder={t("list.view.name")} className="w-full rounded-md border border-field bg-surface px-2.5 py-1.5 text-sm" />
              </label>
              <Button type="submit" variant="primary" disabled={!name.trim()}>
                {t("agent.create")}
              </Button>
            </form>
          )}
        </>
      )}
    </Popover>
  );
}

interface SimpleState {
  query: string;
  letter: string;
}

/**
 * Listy wczytywane w całości (użytkownicy, strony…): filtr alfabetyczny, własne widoki (szukanie + litera) i strony.
 * Szukaniem zarządza wywołujący (`query`), bo bywa po stronie serwera. Zwraca pozycje bieżącej strony, menu widoków
 * (`views`, do `FilterBar extra`), pasek liter (`bar`, w nagłówku ekranu, w karcie pod polem szukania) i stronicowanie (`pager`, w nagłówku ekranu).
 */
export function useClientList<T>({ key, items, nameOf, query, onQuery, inline = false }: { /** lista w karcie: strony zostają pod nią */ inline?: boolean; key: string; items: T[]; nameOf: (item: T) => string; query: string; onQuery: (q: string) => void }): { shown: T[]; total: number; views: ReactNode; bar: ReactNode; pager: ReactNode; /** ustawienia listy dla czatu na ekranie (`useAssistantList`) */ params: (ListParam | false)[] } {
  const t = useT();
  const [letter, setLetter] = useFilterState(`${key}.letter`, "");
  const [page, setPage] = useState(1);
  const [viewId, setViewId] = useFilterState(`${key}.view`, "");
  const [size, setSize] = usePageSize();
  const saved = useSavedViews<SimpleState>(key);
  const sorted = [...items].sort((a, b) => nameOf(a).localeCompare(nameOf(b), "pl"));
  const letters = letterCounts(sorted.map(nameOf));
  const filtered = sorted.filter((i) => matchesLetter(nameOf(i), letter));
  const pages = pageCount(filtered.length, size);
  const here = Math.min(page, pages);
  const state: SimpleState = { query, letter };
  const active = saved.views.find((v) => v.id === viewId);
  const dirty = active ? active.state.query !== query || active.state.letter !== letter : query !== "" || letter !== "";
  const apply = (view: SavedView<SimpleState> | null) => {
    onQuery(view?.state.query ?? "");
    setLetter(view?.state.letter ?? "");
    setViewId(view?.id ?? "");
    setPage(1);
  };
  const bar = <AlphaBar top={!inline} letters={letters} value={letter} onChange={(l) => (setLetter(l), setPage(1))} />;
  const views = (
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
  );
  const pager = <Pagination top={!inline} page={here} size={size} total={filtered.length} onPage={setPage} onSize={(s) => (setSize(s), setPage(1))} />;
  const params = [
    searchParam(t, query, (q) => (onQuery(q), setPage(1))),
    letterParam(t, letter, letters, (l) => (setLetter(l), setPage(1))),
    ...pageParams(t, here, setPage, size, (s) => (setSize(s), setPage(1)), PAGE_SIZES.tiles),
    ...savedViewParams(t, saved.views, viewId, apply, (name, id) => setViewId(saved.save(name, state, id).id)),
  ];
  return { shown: pageSlice(filtered, here, size), total: filtered.length, views, bar, pager, params };
}
