// SPDX-License-Identifier: LicenseRef-ABPM
import { ChevronLeft, ChevronRight, Save, Trash2 } from "lucide-react";
import { useState, type ReactNode } from "react";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import { Button } from "./Button";
import { letterCounts, matchesLetter, pageCount, pageSlice, pageWindow, PAGE_SIZES, usePageSize, type ListKind, useSavedViews, type SavedView } from "./listState";
import { Segmented } from "./Segmented";

/** Strony listy: numery z przerwami, poprzednia i następna, zakres i liczba pozycji na stronie. Przy jednej małej stronie znika. */
export function Pagination({ page, size, total, onPage, onSize, label, kind = "tiles" }: { kind?: ListKind; page: number; size: number; total: number; onPage: (p: number) => void; onSize: (s: number) => void; label?: string }) {
  const t = useT();
  const sizes = PAGE_SIZES[kind];
  if (total <= sizes[0]!) return null;
  const pages = pageCount(total, size);
  const here = Math.min(page, pages);
  return (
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
}

/** Pasek liter: „Wszystkie” i litery, na które zaczynają się nazwy (z liczbą pozycji w podpowiedzi). */
export function AlphaBar({ letters, value, onChange }: { letters: [string, number][]; value: string; onChange: (letter: string) => void }) {
  const t = useT();
  if (letters.length < 2) return null;
  const item = "min-w-7 rounded-md px-1.5 py-0.5 text-center text-sm";
  return (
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
}

/**
 * Własne widoki listy: „Wszystkie” plus zapisane (kliknięcie stosuje ustawienia). `dirty` — bieżące ustawienia różnią się
 * od zapisanych w aktywnym widoku (albo nie ma widoku, a coś jest ustawione): wtedy można zapisać pod nazwą.
 */
export function SavedViewsBar<S>({ views, activeId, dirty, onApply, onSave, onRemove }: { views: SavedView<S>[]; activeId: string; dirty: boolean; onApply: (view: SavedView<S> | null) => void; onSave: (name: string, id?: string) => void; onRemove: (id: string) => void }) {
  const t = useT();
  const [naming, setNaming] = useState(false);
  const [name, setName] = useState("");
  const active = views.find((v) => v.id === activeId);
  if (views.length === 0 && !dirty) return null;
  const choices = [{ value: "", label: t("list.view.all") }, ...views.map((v) => ({ value: v.id, label: v.name }))];
  const submit = () => {
    if (!name.trim()) return;
    onSave(name);
    setName("");
    setNaming(false);
  };
  return (
    <div className="flex flex-wrap items-center gap-2" role="group" aria-label={t("list.view.label")}>
      {views.length > 0 && <Segmented<string> label={t("list.view.label")} value={activeId} onChange={(id) => onApply(views.find((v) => v.id === id) ?? null)} options={choices} />}
      {active && (
        <Button variant="ghost" aria-label={`${t("list.view.delete")}: ${active.name}`} title={t("list.view.delete")} onClick={() => onRemove(active.id)}>
          <Trash2 size={14} aria-hidden />
        </Button>
      )}
      {active && dirty && (
        <Button variant="ghost" onClick={() => onSave(active.name, active.id)}>
          <Save size={14} aria-hidden />
          {t("list.view.update")}
        </Button>
      )}
      {dirty &&
        (naming ? (
          <form
            className="flex items-center gap-1.5"
            onSubmit={(e) => {
              e.preventDefault();
              submit();
            }}
          >
            <input ref={(el) => el?.focus()} value={name} onChange={(e) => setName(e.target.value)} aria-label={t("list.view.name")} placeholder={t("list.view.name")} className="rounded-md border border-field bg-surface px-2.5 py-1.5 text-sm" />
            <Button type="submit" variant="primary" disabled={!name.trim()}>
              {t("common.save")}
            </Button>
            <Button variant="ghost" onClick={() => setNaming(false)}>
              {t("common.cancel")}
            </Button>
          </form>
        ) : (
          <Button variant="ghost" onClick={() => setNaming(true)}>
            <Save size={14} aria-hidden />
            {t("list.view.save_as")}
          </Button>
        ))}
    </div>
  );
}

interface SimpleState {
  query: string;
  letter: string;
}

/**
 * Listy wczytywane w całości (użytkownicy, strony…): filtr alfabetyczny, własne widoki (szukanie + litera) i strony.
 * Szukaniem zarządza wywołujący (`query`), bo bywa po stronie serwera. Zwraca pozycje bieżącej strony, pasek
 * (`bar`, pod polem szukania) i stronicowanie (`pager`, pod listą).
 */
export function useClientList<T>({ key, items, nameOf, query, onQuery }: { key: string; items: T[]; nameOf: (item: T) => string; query: string; onQuery: (q: string) => void }): { shown: T[]; total: number; bar: ReactNode; pager: ReactNode } {
  const [letter, setLetter] = useState("");
  const [page, setPage] = useState(1);
  const [viewId, setViewId] = useState("");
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
  const bar = (
    <>
      <AlphaBar letters={letters} value={letter} onChange={(l) => (setLetter(l), setPage(1))} />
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
  );
  const pager = <Pagination page={here} size={size} total={filtered.length} onPage={setPage} onSize={(s) => (setSize(s), setPage(1))} />;
  return { shown: pageSlice(filtered, here, size), total: filtered.length, bar, pager };
}
