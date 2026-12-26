// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { Pagination, usePageSize } from "@/modules/design_system";
import { api } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { formatTime } from "./runsFormat";

export interface RepairCase {
  id: string;
  kind: "start" | "step";
  status: "analysing" | "awaiting" | "resolved" | "discarded";
  process_id: string;
  process_name: string;
  run_id: string | null;
  step_title: string;
  error: string;
  events: number;
  proposal: { confidence?: number; ai?: boolean };
  resolution: { decision?: string; process?: string; error?: string };
  created_at: string;
  resolved_at: string | null;
}

/** Sprawy asystenta napraw: z jednego przebiegu (`runId`) albo błędy startu, które przebiegu nie utworzyły (`noRun`).
 * Serwer oddaje stronę, `pager` to jej stronicowanie (pod listą). */
export function useRepairCases(filter: { runId?: string; noRun?: boolean }): { items: RepairCase[] | null; total: number; pager: ReactNode } {
  const [items, setItems] = useState<RepairCase[] | null>(null);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [size, setSize] = usePageSize("rows");
  const { runId, noRun } = filter;
  useEffect(() => {
    let alive = true;
    const query = new URLSearchParams({ all: "true", limit: String(size), offset: String((page - 1) * size) });
    if (runId) query.set("run_id", runId);
    if (noRun) query.set("no_run", "true");
    api<{ items: RepairCase[]; total?: number }>(`/repair/cases?${query}`).then(
      (r) => {
        if (!alive) return;
        setItems(r.items);
        setTotal(r.total ?? r.items.length);
      },
      () => alive && setItems([]),
    );
    return () => {
      alive = false;
    };
  }, [runId, noRun, page, size]);
  const pager = <Pagination kind="rows" page={page} size={size} total={total} onPage={setPage} onSize={(s) => (setSize(s), setPage(1))} />;
  return { items, total, pager };
}

/** Lista spraw napraw: co AI zaproponowała i jak się skończyło. W przebiegu nazwa procesu jest zbędna, widać krok. */
export function RepairCaseList({ items, showProcess }: { items: RepairCase[]; showProcess?: boolean }) {
  const t = useT();
  return (
    <ul aria-label={t("nav.repairs")} className="divide-y divide-border overflow-hidden rounded-lg border border-border bg-surface">
      {items.map((c) => {
        const what = `${t(`repair.kind.${c.kind}`)}${c.kind === "step" && c.step_title ? `: ${c.step_title}` : ""}`;
        return (
          <li key={c.id} className="grid gap-x-3 gap-y-0.5 px-3 py-2 sm:grid-cols-[minmax(0,2fr)_minmax(0,3fr)_9rem]">
            <span className="truncate text-sm font-medium">
              {showProcess ? (
                <>
                  <Link to={c.run_id ? `/runs/${c.run_id}` : `/processes/${c.process_id}`} className="link">
                    {c.process_name}
                  </Link>
                  <span className="font-normal text-muted">{` · ${what}`}</span>
                </>
              ) : (
                what
              )}
            </span>
            <span className="truncate text-xs text-muted" title={c.error}>
              {t(`repair.status.${c.status}`)}
              {c.status === "resolved" && c.resolution.process === "applied" ? ` · ${t("repair.process_changed")}` : ""}
              {c.kind === "start" && c.events > 1 ? ` · ${t("repair.events_count", { count: c.events })}` : ""}
              {c.proposal.ai && typeof c.proposal.confidence === "number" ? ` · ${t("repair.confidence", { value: c.proposal.confidence })}` : ""}
              {c.error ? ` · ${c.error}` : ""}
            </span>
            <span className="text-xs text-muted sm:text-right">{formatTime(c.created_at)}</span>
          </li>
        );
      })}
    </ul>
  );
}
