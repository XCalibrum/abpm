// SPDX-License-Identifier: LicenseRef-ABPM
import { ChevronDown, ChevronLeft, ChevronRight, ChevronUp } from "lucide-react";
import { useState } from "react";
import { Button, Segmented } from "@/modules/design_system";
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
}: {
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
  const pages = Math.ceil(items.length / PAGE);
  const shown = Math.min(page, pages - 1);
  const total = processes.reduce((sum, p) => sum + p.count, 0);
  const nameOf = (name: string) => name || t("tasks.queue.no_process");

  return (
    <nav aria-label={t("tasks.queue")} className="rounded-lg border border-border bg-surface">
      <div className="flex flex-wrap items-center gap-2 px-2 py-1.5">
        <Button variant="ghost" aria-label={t("tasks.queue.prev")} disabled={at <= 0} onClick={() => onSelect(items[at - 1]!.id)}>
          <ChevronLeft size={16} aria-hidden />
        </Button>
        <span className="text-sm font-medium" aria-live="polite">
          {t("tasks.queue.position", { n: at + 1, total: items.length })}
        </span>
        <Button variant="ghost" aria-label={t("tasks.queue.next")} disabled={at >= items.length - 1} onClick={() => onSelect(items[at + 1]!.id)}>
          <ChevronRight size={16} aria-hidden />
        </Button>
        <Button
          variant="ghost"
          className="ml-auto"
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
      {processes.length > 1 && (
        <div className="border-t border-border px-2 py-1.5">
          <Segmented
            label={t("tasks.queue.process")}
            value={process === null ? "*" : `=${process}`}
            onChange={(v) => onProcess(v === "*" ? null : v.slice(1))}
            options={[
              { value: "*", label: `${t("results.all")} (${total})` },
              ...processes.map((p) => ({ value: `=${p.name}`, label: `${nameOf(p.name)} (${p.count})` })),
            ]}
          />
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
