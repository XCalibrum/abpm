// SPDX-License-Identifier: LicenseRef-ABPM
import { AlertTriangle, CheckCircle2, CirclePause, Hourglass, Loader2, MessageCircleQuestion, Play, Search, SlidersHorizontal, Square, Trash2, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Alert, Button, ConfirmDialog, EmptyState, EntitiesFilter, entityResolver, LinkButton, MultiSegmented, Page, Pagination, PAGE_SIZES, SavedViewsMenu, Segmented, useSavedViews, usePageSize, type SavedView, FilterRow } from "@/modules/design_system";
import { processSource } from "@/modules/process_editor/processApi";
import { api, humanMessage } from "@/shared/api";
import { pageParams, savedViewParams, searchParam, useAssistantList } from "@/shared/assistantList";
import { useT } from "@/shared/i18n";
import { isRunBoundary, useLiveReload } from "@/shared/live";
import { RepairCaseList, useRepairCases } from "./RepairCases";
import { WaitingEffects } from "./RunEffects";
import { OPEN, statusKey, type RunStatus, type RunSummary } from "./runsApi";
import { formatTime } from "./runsFormat";
import { useFilterState } from "@/shared/filterState";
import { joinValues, splitValues } from "@/shared/filterValues";

export { formatTime };

export const STATUS_ICONS: Record<RunStatus, { icon: typeof Play; tone: string; spin?: boolean }> = {
  running: { icon: Loader2, tone: "text-accent", spin: true },
  waiting_human: { icon: MessageCircleQuestion, tone: "text-warning" },
  waiting_time: { icon: Hourglass, tone: "text-muted" },
  paused: { icon: CirclePause, tone: "text-warning" },
  succeeded: { icon: CheckCircle2, tone: "text-success" },
  failed: { icon: AlertTriangle, tone: "text-danger" },
  cancelled: { icon: Square, tone: "text-muted" },
};

export function StatusMark({ status, size = 18 }: { status: RunStatus; size?: number }) {
  const t = useT();
  const { icon: Icon, tone, spin } = STATUS_ICONS[status];
  return <Icon size={size} aria-label={t(`run.status.${status}`)} className={`${tone} ${spin ? "motion-safe:animate-spin" : ""}`} />;
}

const PILL: Record<RunStatus, string> = {
  running: "bg-accent/10 text-accent",
  waiting_human: "bg-warning/10 text-warning",
  waiting_time: "bg-raised text-muted",
  paused: "bg-warning/10 text-warning",
  succeeded: "bg-success/10 text-success",
  failed: "bg-danger/10 text-danger",
  cancelled: "bg-raised text-muted",
};

/** Status jako plakietka: ikona i słowo, żeby stan było widać bez czytania całego wiersza. */
function StatusPill({ run }: { run: RunSummary }) {
  const { status } = run;
  const t = useT();
  const { icon: Icon, spin } = STATUS_ICONS[status];
  return (
    <span className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-medium ${PILL[status]}`}>
      <Icon size={13} aria-hidden className={spin ? "motion-safe:animate-spin" : ""} />
      {t(statusKey(run))}
    </span>
  );
}

type Period = "all" | "day" | "week" | "month";
const PERIOD_MS: Record<Exclude<Period, "all">, number> = { day: 86_400_000, week: 7 * 86_400_000, month: 30 * 86_400_000 };

interface RunsState {
  filter: string;
  query: string;
  period: Period;
  process: string;
}

type Filter = "all" | "open" | "waiting" | "repair" | "failed" | "done";
const FILTERS = ["open", "waiting", "repair", "failed", "done"] as const;
const FILTER_STATUS: Record<Filter, string> = {
  all: "",
  open: OPEN.join(","),
  waiting: "waiting_human",
  repair: "failed",
  failed: "failed,cancelled",
  done: "succeeded",
};
const PROCESS_SOURCE = processSource();
/** źródła startu z krótkim opisem na liście (ręczny start i rozmowa bez dopisku) */
const SOURCE_SHORT = ["event", "schedule", "subprocess", "error", "web_form", "app", "record_trigger"];

/**
 * Przebiegi procesów jako zwarta lista (może być ich tysiące): filtr statusu, szukanie po nazwie, filtr procesu
 * (`?process=`), strony po 50. Odświeża bieżącą stronę, dopóki coś na niej trwa (i po starcie albo końcu przebiegu).
 */
export function RunsPage() {
  const t = useT();
  const [size, setSize] = usePageSize("rows");
  const saved = useSavedViews<RunsState>("runs");
  const [viewId, setViewId] = useFilterState("view", "");
  // kilka stanów naraz; „all” to zapis sprzed wielokrotnego wyboru
  const [filter, setFilter] = useFilterState<string>("status", "");
  const states = splitValues(filter).filter((f): f is Filter => f !== "all" && f in FILTER_STATUS);
  const [query, setQuery] = useFilterState("query", "");
  const [search, setSearch] = useState(() => query.trim());
  const [items, setItems] = useState<RunSummary[] | null>(null);
  const [total, setTotal] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [offset, setOffset] = useState(0);
  const [params, setParams] = useSearchParams();
  const [keptProcess, setKeptProcess] = useFilterState("process", "");
  const processId = params.get("process") ?? keptProcess;
  const [period, setPeriod] = useFilterState<Period>("period", "all");
  const [more, setMore] = useFilterState("filtersOpen", false);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [confirming, setConfirming] = useState(false);

  useEffect(() => {
    const id = setTimeout(() => setSearch(query.trim()), 250);
    return () => clearTimeout(id);
  }, [query]);

  // zmiana filtra, szukania albo procesu wraca na pierwszą stronę
  useEffect(() => setOffset(0), [filter, search, processId, period]);

  const fetchPage = useCallback(() => {
    const query = new URLSearchParams({ limit: String(size), offset: String(offset) });
    const chosen = splitValues(filter).filter((f): f is Filter => f !== "all" && f in FILTER_STATUS);
    // „czeka na naprawę” to osobny warunek serwera: łączy się ze stanami przez LUB
    const wanted = [...new Set(chosen.filter((f) => f !== "repair").flatMap((f) => FILTER_STATUS[f].split(",")))];
    if (wanted.length) query.set("status", wanted.join(","));
    if (chosen.includes("repair")) query.set("repair", "true");
    if (search) query.set("q", search);
    if (processId) query.set("process_id", processId);
    if (period !== "all") query.set("since", new Date(Date.now() - PERIOD_MS[period]).toISOString());
    return api<{ items: RunSummary[]; total: number }>(`/process-runs?${query}`);
  }, [filter, search, processId, offset, period, size]);
  const anyOpen = items?.some((r) => OPEN.includes(r.status)) ?? true;
  const { items: startErrors, total: startErrorsTotal, pager: startErrorsPager } = useRepairCases({ noRun: true });
  const state: RunsState = { filter, query, period, process: processId };
  const active = saved.views.find((v) => v.id === viewId);
  const dirty = active ? JSON.stringify(active.state) !== JSON.stringify(state) : states.length > 0 || query !== "" || period !== "all" || processId !== "";
  const activeFilters = Number(period !== "all") + Number(processId !== "");
  const setProcess = (id: string) => {
    setKeptProcess(id);
    if (id) params.set("process", id);
    else params.delete("process");
    setParams(params, { replace: true });
  };
  const apply = (view: SavedView<RunsState> | null) => {
    setFilter(view?.state.filter === "all" ? "" : (view?.state.filter ?? ""));
    setQuery(view?.state.query ?? "");
    setPeriod(view?.state.period ?? "all");
    setProcess(view?.state.process ?? "");
    setViewId(view?.id ?? "");
  };

  useEffect(() => {
    let stop = false;
    setItems(null);
    fetchPage().then(
      (r) => !stop && (setItems(r.items), setTotal(r.total), setError(null)),
      (e: unknown) => !stop && setError(humanMessage(e)),
    );
    return () => void (stop = true);
  }, [fetchPage]);

  // zdarzenia strumienia na żywo (start i koniec pracy agenta) odświeżają listę od razu,
  // a odpytywanie co 4 s wraca, gdy strumień jest offline
  const refreshRef = useRef<() => void>(() => undefined);
  const live = useLiveReload(isRunBoundary, () => refreshRef.current());
  useEffect(() => {
    let stop = false;
    const refresh = () => void fetchPage().then((r) => !stop && (setItems(r.items), setTotal(r.total)), () => undefined);
    refreshRef.current = refresh;
    if (!anyOpen) return () => void (stop = true);
    const timer = setInterval(refresh, live ? 15000 : 4000);
    return () => {
      stop = true;
      clearInterval(timer);
    };
  }, [anyOpen, fetchPage, live]);

  useAssistantList({
    params: [
      { key: "status", label: t("run.filter"), value: joinValues(states), set: setFilter, multi: true, options: [{ value: "", label: t("run.filter.all") }, ...FILTERS.map((f) => ({ value: f, label: t(`run.filter.${f}`) }))] },
      searchParam(t, query, setQuery),
      { key: "period", label: t("run.period"), value: period, set: setPeriod, options: (["all", "day", "week", "month"] as Period[]).map((p) => ({ value: p, label: t(`run.period.${p}`) })) },
      { key: "process", label: t("run.filter_process"), value: processId, set: setProcess, multi: true, resolve: entityResolver(PROCESS_SOURCE, (name) => t("view.param.no_match", { name })) },
      ...pageParams(t, Math.floor(offset / size) + 1, (p) => setOffset((p - 1) * size), size, (n) => (setSize(n), setOffset(0)), PAGE_SIZES.rows),
      ...savedViewParams(t, saved.views, viewId, apply, (name, id) => setViewId(saved.save(name, state, id).id)),
    ],
    total,
    items: (items ?? []).map((r) => ({ id: r.id, name: `${r.name} (${t(statusKey(r))})` })),
    open: "/runs/{id}",
    ready: items !== null && search === query.trim(),
  });

  const toggle = (id: string) =>
    setSelected((cur) => {
      const next = new Set(cur);
      if (!next.delete(id)) next.add(id);
      return next;
    });
  const removeSelected = async () => {
    try {
      await api("/process-runs/delete", { method: "POST", body: { ids: [...selected] } });
      setItems((cur) => (cur ?? []).filter((r) => !selected.has(r.id)));
      setTotal((n) => n - selected.size);
      setSelected(new Set());
      setError(null);
    } catch (e) {
      setError(humanMessage(e));
    }
    setConfirming(false);
  };

  return (
    <Page title={t("nav.runs")} actions={<LinkButton to="/runs/foreign">{t("foreign.open")}</LinkButton>}>
      {error && <Alert>{error}</Alert>}
      <div className="flex flex-wrap items-center gap-3">
        <MultiSegmented
          label={t("run.filter")}
          value={joinValues(states)}
          onChange={setFilter}
          allLabel={t("run.filter.all")}
          options={FILTERS.map((f) => ({ value: f, label: t(`run.filter.${f}`) }))}
        />
        <label className="relative min-w-48 flex-1 sm:max-w-xs">
          <span className="sr-only">{t("run.search")}</span>
          <Search size={14} aria-hidden className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-muted" />
          <input type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder={t("run.search")} className="w-full rounded-md border border-field bg-surface py-1.5 pl-8 pr-2.5 text-sm" />
        </label>
        <Button variant="ghost" aria-expanded={more} onClick={() => setMore((m) => !m)}>
          <SlidersHorizontal size={14} aria-hidden />
          {activeFilters > 0 ? t("log.filters_active", { count: activeFilters }) : t("log.filters")}
        </Button>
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
        {selected.size > 0 && (
          <Button onClick={() => setConfirming(true)}>
            <Trash2 size={14} aria-hidden />
            {t("run.delete_selected", { count: selected.size })}
          </Button>
        )}
      </div>
      {(more || activeFilters > 0) && (
        <div className="space-y-2 rounded-lg border border-border bg-surface p-2.5">
          <FilterRow label={t("run.filter_process")}>
            <EntitiesFilter label={t("run.filter_process")} source={PROCESS_SOURCE} value={processId} onChange={setProcess} allLabel={t("run.filter_process_all")} />
          </FilterRow>
          <FilterRow label={t("run.period")}>
            <Segmented
              chips
              label={t("run.period")}
              value={period}
              onChange={setPeriod}
              options={(["all", "day", "week", "month"] as Period[]).map((p) => ({ value: p, label: t(`run.period.${p}`) }))}
            />
          </FilterRow>
          {activeFilters > 0 && (
            <button
              type="button"
              onClick={() => {
                setPeriod("all");
                setProcess("");
              }}
              className="inline-flex items-center gap-1 text-xs link"
            >
              <X size={12} aria-hidden />
              {t("run.filters_clear")}
            </button>
          )}
        </div>
      )}
      <ConfirmDialog open={confirming} onOpenChange={setConfirming} title={t("run.delete_title")} message={t("run.delete_selected_confirm", { count: selected.size })} confirmLabel={t("common.delete")} onConfirm={removeSelected} />
      <WaitingEffects />
      {items && items.length === 0 && <EmptyState icon={CirclePause} text={t(states.length === 0 && !search && !processId && period === "all" ? "empty.runs" : "empty.runs_filtered")} />}
      {items && items.length > 0 && (
        <ul aria-label={t("nav.runs")} className="divide-y divide-border overflow-hidden rounded-lg border border-border bg-surface">
          {items.map((r) => {
            const detail = r.status === "running" || r.status === "waiting_human" ? r.current_title : r.error;
            const source = r.source && SOURCE_SHORT.includes(r.source.kind) ? t(`run.source.short.${r.source.kind}`, { label: r.source.label }) : "";
            return (
              <li key={r.id} className="flex items-center hover:bg-raised">
                <input
                  type="checkbox"
                  className="ml-3 h-4 w-4 shrink-0 disabled:opacity-30"
                  aria-label={t("run.select", { name: r.name })}
                  checked={selected.has(r.id)}
                  disabled={OPEN.includes(r.status)}
                  onChange={() => toggle(r.id)}
                />
                <Link to={`/runs/${r.id}`} className="grid min-w-0 flex-1 grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 gap-y-1 px-3 py-3 sm:grid-cols-[9.5rem_minmax(0,1fr)_auto]">
                  <span className="order-2 sm:order-none">
                    <StatusPill run={r} />
                  </span>
                  <span className="order-1 col-span-2 min-w-0 sm:order-none sm:col-span-1">
                    <span className="block truncate text-sm font-medium">{r.name}</span>
                    {(detail || r.repair || source) && <span className="block truncate text-xs text-muted">{[r.repair ? t("repair.waiting") : "", detail ?? "", source].filter(Boolean).join(" · ")}</span>}
                  </span>
                  <span className="order-3 text-right text-xs text-muted sm:order-none">{formatTime(r.created_at)}</span>
                </Link>
              </li>
            );
          })}
        </ul>
      )}
      {items && <Pagination top kind="rows" label={t("run.pages")} page={Math.floor(offset / size) + 1} size={size} total={total} onPage={(p) => setOffset((p - 1) * size)} onSize={(n) => (setSize(n), setOffset(0))} />}
      {startErrors && startErrors.length > 0 && (
        <details className="group rounded-lg border border-border bg-surface">
          <summary className="cursor-pointer list-none px-4 py-2 text-sm font-medium">{t("run.start_errors", { count: startErrorsTotal })}</summary>
          <div className="space-y-2 border-t border-border p-3">
            <RepairCaseList items={startErrors} showProcess />
            {startErrorsPager}
          </div>
        </details>
      )}
    </Page>
  );
}
