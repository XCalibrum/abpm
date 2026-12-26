// SPDX-License-Identifier: LicenseRef-ABPM
import { ChevronDown, ChevronLeft, ChevronRight, ChevronUp, Filter, Search, SlidersHorizontal, X } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Button, Modal, Segmented } from "@/modules/design_system";
import { useT } from "@/shared/i18n";
import { formatTime } from "./runsFormat";
import type { HumanTask } from "./runsApi";

const PAGE = 10;

/**
 * Kolejka zadań nad otwartym zadaniem: które to z ilu, poprzednie i następne, podsumowanie po procesach (zarazem
 * filtr) oraz rozwijana lista do skoku w dowolne miejsce.
 */
export function TasksQueue({
  items,
  current,
  onSelect,
  processes,
  process,
  onProcess,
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
  /** zadania po filtrach, w wybranej kolejności */
  items: HumanTask[];
  current: HumanTask;
  onSelect: (id: string) => void;
  processes: { name: string; count: number }[];
  process: string | null;
  onProcess: (name: string | null) => void;
}) {
  const t = useT();
  const at = items.findIndex((i) => i.id === current.id);
  const [open, setOpen] = useState(false);
  const [page, setPage] = useState(0);
  const [picking, setPicking] = useState(false);
  const [tools, setTools] = useState(false);
  const pages = Math.ceil(items.length / PAGE);
  const shown = Math.min(page, pages - 1);
  const total = processes.reduce((sum, p) => sum + p.count, 0);
  const nameOf = (name: string) => name || t("tasks.queue.no_process");

  return (
    <nav aria-label={t("tasks.queue")} className="rounded-lg border border-border bg-surface">
      <div className="flex flex-wrap items-center gap-2 px-2 py-1.5">
        {lead && <div className="-my-1.5 mr-2 self-stretch [&>div]:h-full [&>div]:border-b-0">{lead}</div>}
        <Button variant="ghost" aria-label={t("tasks.queue.prev")} disabled={at <= 0} onClick={() => onSelect(items[at - 1]!.id)}>
          <ChevronLeft size={16} aria-hidden />
        </Button>
        <span className="text-sm font-medium" aria-live="polite">
          {t("tasks.queue.position", { n: at + 1, total: items.length })}
        </span>
        <Button variant="ghost" aria-label={t("tasks.queue.next")} disabled={at >= items.length - 1} onClick={() => onSelect(items[at + 1]!.id)}>
          <ChevronRight size={16} aria-hidden />
        </Button>
        {processes.length > 1 && (
          <>
            <Button variant="ghost" onClick={() => setPicking(true)} aria-haspopup="dialog">
              <Filter size={14} aria-hidden />
              {process === null ? t("tasks.queue.process_all", { count: total, n: processes.length }) : t("tasks.queue.process_one", { name: nameOf(process), count: processes.find((p) => p.name === process)?.count ?? 0 })}
            </Button>
            {process !== null && (
              <Button variant="ghost" aria-label={t("tasks.queue.process_clear")} title={t("tasks.queue.process_clear")} onClick={() => onProcess(null)}>
                <X size={14} aria-hidden />
              </Button>
            )}
            <ProcessPicker open={picking} onOpenChange={setPicking} processes={processes} total={total} current={process} nameOf={nameOf} onPick={onProcess} />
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
            setPage(Math.floor(at / PAGE));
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
            {items.slice(shown * PAGE, (shown + 1) * PAGE).map((task) => (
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
                {t("mcp.prev_page")}
              </Button>
              <span>{t("picker.range", { from: shown * PAGE + 1, to: Math.min(items.length, (shown + 1) * PAGE), total: items.length })}</span>
              <Button variant="ghost" disabled={shown >= pages - 1} onClick={() => setPage(shown + 1)}>
                {t("mcp.next_page")}
              </Button>
            </div>
          )}
        </div>
      )}
    </nav>
  );
}

/** Wybór procesu do filtra kolejki: szukanie po nazwie i strony (procesów z zadaniami może być wiele). */
function ProcessPicker({ open, onOpenChange, processes, total, current, nameOf, onPick }: { open: boolean; onOpenChange: (o: boolean) => void; processes: { name: string; count: number }[]; total: number; current: string | null; nameOf: (name: string) => string; onPick: (name: string | null) => void }) {
  const t = useT();
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(0);
  const needle = query.trim().toLocaleLowerCase("pl");
  const found = processes.filter((p) => !needle || nameOf(p.name).toLocaleLowerCase("pl").includes(needle));
  const pages = Math.max(1, Math.ceil(found.length / PAGE));
  const shown = Math.min(page, pages - 1);
  const choose = (name: string | null) => {
    onPick(name);
    onOpenChange(false);
    setQuery("");
    setPage(0);
  };
  const row = (key: string, label: string, count: number, active: boolean, name: string | null) => (
    <li key={key}>
      <button type="button" aria-current={active ? "true" : undefined} onClick={() => choose(name)} className={`flex w-full items-baseline gap-3 px-3 py-2 text-left text-sm hover:bg-raised ${active ? "bg-accent/10 font-medium" : ""}`}>
        <span className="min-w-0 flex-1 truncate">{label}</span>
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
        {!needle && shown === 0 && row("*", t("results.all"), total, current === null, null)}
        {found.slice(shown * PAGE, (shown + 1) * PAGE).map((p) => row(`=${p.name}`, nameOf(p.name), p.count, current === p.name, p.name))}
        {found.length === 0 && <li className="px-3 py-2 text-sm text-muted">{t("tasks.queue.no_match")}</li>}
      </ul>
      {pages > 1 && (
        <div className="mt-1 flex items-center justify-between gap-2 text-xs text-muted">
          <Button variant="ghost" disabled={shown === 0} onClick={() => setPage(shown - 1)}>
            {t("mcp.prev_page")}
          </Button>
          <span>{t("picker.range", { from: shown * PAGE + 1, to: Math.min(found.length, (shown + 1) * PAGE), total: found.length })}</span>
          <Button variant="ghost" disabled={shown >= pages - 1} onClick={() => setPage(shown + 1)}>
            {t("mcp.next_page")}
          </Button>
        </div>
      )}
    </Modal>
  );
}