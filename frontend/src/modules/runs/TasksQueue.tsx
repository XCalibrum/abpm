// SPDX-License-Identifier: LicenseRef-ABPM
import { Check, ChevronDown, ChevronLeft, ChevronRight, ChevronUp, Filter, Search, SlidersHorizontal, X } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { Button, Modal, Segmented } from "@/modules/design_system";
import { useFilterState } from "@/shared/filterState";
import { useT } from "@/shared/i18n";
import { formatTime } from "./runsFormat";
import type { HumanTask } from "./runsApi";

const PAGE = 10;
/** tyle zadań kolejki serwer oddaje naraz */
export const QUEUE_PAGE = PAGE;

/**
 * Kolejka zadań nad otwartym zadaniem: które to z ilu, poprzednie i następne, podsumowanie po procesach (zarazem
 * filtr) oraz rozwijana lista do skoku w dowolne miejsce.
 */
export function TasksQueue({
  items,
  offset,
  total: found,
  loadPage,
  onStep,
  current,
  onSelect,
  processes,
  selected,
  onSelected,
  query,
  onQuery,
  order,
  onOrder,
  lead,
}: {
  /** zakładki ekranu, wstawione na początku rzędu */
  lead?: ReactNode;
  query: string;
  onQuery: (v: string) => void;
  order: "oldest" | "newest";
  onOrder: (v: "oldest" | "newest") => void;
  /** strona zadań po filtrach, w wybranej kolejności */
  items: HumanTask[];
  /** które z kolei jest pierwsze zadanie strony i ile ich pasuje */
  offset: number;
  total: number;
  loadPage: (offset: number) => Promise<HumanTask[]>;
  onStep: (by: 1 | -1) => void;
  current: HumanTask;
  onSelect: (id: string) => void;
  processes: { name: string; count: number }[];
  selected: string[];
  onSelected: (names: string[]) => void;
}) {
  const t = useT();
  const at = items.findIndex((i) => i.id === current.id);
  const [open, setOpen] = useState(false);
  const [page, setPage] = useState(0);
  const [picking, setPicking] = useState(false);
  const [tools, setTools] = useFilterState("filtersOpen", false, "tasks.queue");
  const pages = Math.max(1, Math.ceil(found / PAGE));
  const shown = Math.min(page, pages - 1);
  // strona listy: ta z otwartym zadaniem jest już pobrana, inne dociągamy bez zmiany zadania
  const here = shown === Math.floor(offset / PAGE);
  const [other, setOther] = useState<{ page: number; items: HumanTask[] } | null>(null);
  useEffect(() => {
    if (!open || here) return;
    let live = true;
    void loadPage(shown * PAGE).then(
      (r) => live && setOther({ page: shown, items: r }),
      () => live && setOther({ page: shown, items: [] }),
    );
    return () => {
      live = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- loadPage zmienia się razem z filtrami, a te zamykają stronę
  }, [open, here, shown]);
  const listed = here ? items : other?.page === shown ? other.items : [];
  const total = processes.reduce((sum, p) => sum + p.count, 0);
  const nameOf = (name: string) => name || t("tasks.queue.no_process");

  return (
    <nav aria-label={t("tasks.queue")} className="rounded-lg border border-border bg-surface">
      <div className="flex flex-wrap items-center gap-2 px-2 py-1.5">
        {lead && <div className="-my-1.5 mr-2 self-stretch [&>div]:h-full [&>div]:border-b-0">{lead}</div>}
        <Button variant="ghost" aria-label={t("tasks.queue.prev")} disabled={offset + at <= 0} onClick={() => onStep(-1)}>
          <ChevronLeft size={16} aria-hidden />
        </Button>
        <span className="text-sm font-medium" aria-live="polite">
          {t("tasks.queue.position", { n: offset + at + 1, total: found })}
        </span>
        <Button variant="ghost" aria-label={t("tasks.queue.next")} disabled={offset + at >= found - 1} onClick={() => onStep(1)}>
          <ChevronRight size={16} aria-hidden />
        </Button>
        {processes.length > 1 && (
          <>
            <Button variant="ghost" onClick={() => setPicking(true)} aria-haspopup="dialog">
              <Filter size={14} aria-hidden />
              {selected.length === 0 ? t("tasks.queue.process_all", { count: total, n: processes.length }) : t("tasks.queue.process_one", { name: selected.map(nameOf).join(", "), count: processes.reduce((sum, p) => sum + (selected.includes(p.name) ? p.count : 0), 0) })}
            </Button>
            {selected.length > 0 && (
              <Button variant="ghost" aria-label={t("tasks.queue.process_clear")} title={t("tasks.queue.process_clear")} onClick={() => onSelected([])}>
                <X size={14} aria-hidden />
              </Button>
            )}
            <ProcessPicker open={picking} onOpenChange={setPicking} processes={processes} total={total} selected={selected} nameOf={nameOf} onChange={onSelected} />
          </>
        )}
        <Button variant="ghost" className="ml-auto" aria-expanded={tools} onClick={() => setTools(!tools)}>
          <SlidersHorizontal size={14} aria-hidden />
          {query.trim() ? `${t("filters.title")}: ${query.trim()}` : t("filters.title")}
        </Button>
        <Button
          variant="ghost"
         
          aria-expanded={open}
          onClick={() => {
            setPage(Math.floor((offset + at) / PAGE));
            setOpen(!open);
          }}
        >
          {open ? <ChevronUp size={14} aria-hidden /> : <ChevronDown size={14} aria-hidden />}
          {t(open ? "tasks.queue.hide" : "tasks.queue.show")}
        </Button>
      </div>
      {tools && (
        <div role="group" aria-label={t("filters.title")} className="flex flex-wrap items-center gap-2 border-t border-border px-2 py-1.5">
          <label className="relative block min-w-48 flex-1">
            <span className="sr-only">{t("tasks.queue.search")}</span>
            <Search size={14} aria-hidden className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-muted" />
            <input type="search" value={query} onChange={(e) => onQuery(e.target.value)} placeholder={t("tasks.queue.search")} className="w-full rounded-md border border-field bg-surface py-1.5 pl-8 pr-2.5 text-sm" />
          </label>
          <Segmented label={t("tasks.queue.order")} value={order} onChange={onOrder} options={(["oldest", "newest"] as const).map((v) => ({ value: v, label: t(`tasks.queue.order.${v}`) }))} />
        </div>
      )}
      {open && (
        <div className="border-t border-border">
          <ul aria-label={t("tasks.queue.list")} className="divide-y divide-border">
            {listed.slice(0, PAGE).map((task) => (
              <li key={task.id}>
                <button
                  type="button"
                  aria-current={task.id === current.id ? "true" : undefined}
                  onClick={() => {
                    onSelect(task.id);
                    setOpen(false);
                  }}
                  className={`flex w-full flex-wrap items-baseline gap-x-3 px-3 py-2 text-left text-sm hover:bg-raised ${task.id === current.id ? "bg-accent/10 font-medium" : ""}`}
                >
                  <span className="min-w-0 flex-1 truncate">{task.title}</span>
                  {task.claim && !task.claim.mine && <span className="text-xs text-muted">{t("claim.other", { name: task.claim.name, time: formatTime(task.claim.since) })}</span>}
                  <span className="text-xs text-muted">{nameOf(task.process_name ?? "")}</span>
                  <span className="text-xs text-muted">{formatTime(task.created_at)}</span>
                </button>
              </li>
            ))}
          </ul>
          {pages > 1 && (
            <div className="flex items-center justify-between gap-2 border-t border-border px-2 py-1 text-xs text-muted">
              <Button variant="ghost" disabled={shown === 0} onClick={() => setPage(shown - 1)}>
                {t("tasks.queue.page_prev")}
              </Button>
              <span>{t("picker.range", { from: shown * PAGE + 1, to: Math.min(found, (shown + 1) * PAGE), total: found })}</span>
              <Button variant="ghost" disabled={shown >= pages - 1} onClick={() => setPage(shown + 1)}>
                {t("tasks.queue.page_next")}
              </Button>
            </div>
          )}
        </div>
      )}
    </nav>
  );
}

/** Wybór procesu do filtra kolejki: szukanie po nazwie i strony (procesów z zadaniami może być wiele). */
function ProcessPicker({ open, onOpenChange, processes, total, selected, nameOf, onChange }: { open: boolean; onOpenChange: (o: boolean) => void; processes: { name: string; count: number }[]; total: number; selected: string[]; nameOf: (name: string) => string; onChange: (names: string[]) => void }) {
  const t = useT();
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(0);
  const needle = query.trim().toLocaleLowerCase("pl");
  const found = processes.filter((p) => !needle || nameOf(p.name).toLocaleLowerCase("pl").includes(needle));
  const pages = Math.max(1, Math.ceil(found.length / PAGE));
  const shown = Math.min(page, pages - 1);
  /** `null` („wszystkie”) czyści wybór i zamyka okno; proces włącza się albo wyłącza, okno zostaje */
  const choose = (name: string | null) => {
    if (name !== null) return onChange(selected.includes(name) ? selected.filter((n) => n !== name) : [...selected, name]);
    onChange([]);
    onOpenChange(false);
    setQuery("");
    setPage(0);
  };
  const row = (key: string, label: string, count: number, active: boolean, name: string | null) => (
    <li key={key}>
      <button type="button" aria-pressed={active} onClick={() => choose(name)} className={`flex w-full items-baseline gap-3 px-3 py-2 text-left text-sm hover:bg-raised ${active ? "bg-accent/10 font-medium" : ""}`}>
        <span className="min-w-0 flex-1 truncate">{label}</span>
        {active && <Check size={14} aria-hidden className="shrink-0 self-center text-accent" />}
        <span className="text-xs text-muted">{count}</span>
      </button>
    </li>
  );
  return (
    <Modal open={open} onOpenChange={onOpenChange} title={t("tasks.queue.process")}>
      <label className="flex items-center gap-2 rounded-md border border-field px-2">
        <Search size={14} aria-hidden className="text-muted" />
        <input type="search" value={query} onChange={(e) => { setQuery(e.target.value); setPage(0); }} placeholder={t("tasks.queue.process_search")} aria-label={t("tasks.queue.process_search")} className="h-9 min-w-0 flex-1 bg-transparent text-sm focus:outline-none" />
      </label>
      <ul aria-label={t("tasks.queue.process")} className="mt-2 divide-y divide-border rounded-md border border-border">
        {!needle && shown === 0 && row("*", t("results.all"), total, selected.length === 0, null)}
        {found.slice(shown * PAGE, (shown + 1) * PAGE).map((p) => row(`=${p.name}`, nameOf(p.name), p.count, selected.includes(p.name), p.name))}
        {found.length === 0 && <li className="px-3 py-2 text-sm text-muted">{t("tasks.queue.no_match")}</li>}
      </ul>
      {pages > 1 && (
        <div className="mt-1 flex items-center justify-between gap-2 text-xs text-muted">
          <Button variant="ghost" disabled={shown === 0} onClick={() => setPage(shown - 1)}>
            {t("tasks.queue.page_prev")}
          </Button>
          <span>{t("picker.range", { from: shown * PAGE + 1, to: Math.min(found.length, (shown + 1) * PAGE), total: found.length })}</span>
          <Button variant="ghost" disabled={shown >= pages - 1} onClick={() => setPage(shown + 1)}>
            {t("tasks.queue.page_next")}
          </Button>
        </div>
      )}
    </Modal>
  );
}