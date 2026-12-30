// SPDX-License-Identifier: LicenseRef-ABPM
import { BarChart3, Bot, Clock, Coins, Hash, SlidersHorizontal, Timer, Users, Workflow, X, type LucideIcon } from "lucide-react";
import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { PAGE_SIZES, entityResolver, Alert, Card, ChoiceField, EmptyState, Page, Pagination, PERSON_SOURCE, PickerChoiceField, Segmented, Tabs, usePageSize, type PickerSource } from "@/modules/design_system";
import { Chart, type ChartLook } from "@/modules/pages/charts";
import { api, humanMessage } from "@/shared/api";
import { pageParams, useAssistantList, type ListParam } from "@/shared/assistantList";
import { useLocale, useT } from "@/shared/i18n";
import { formatDuration } from "./RunMetrics";
import { formatTime } from "./runsFormat";
import { useFilterState } from "@/shared/filterState";

const PERIODS = { day: 1, week: 7, month: 30, quarter: 90, year: 365 } as const;
type Period = keyof typeof PERIODS;
const SOURCES = ["chat", "page", "desktop", "mobile", "builder", "process", "agent", "repair", "assist", "relations"] as const;
const TABS = ["process", "agent", "user", "model", "source", "calls"] as const;
type Tab = (typeof TABS)[number];
type GroupBy = Exclude<Tab, "calls">;
const GROUP_SORTS = ["cost", "tokens", "calls", "avg_ms", "max_ms"] as const;
type GroupSort = (typeof GROUP_SORTS)[number];
const CALL_SORTS = ["created", "cost", "tokens", "duration"] as const;
type CallSort = (typeof CALL_SORTS)[number];
const METRICS = ["cost", "tokens", "calls"] as const;
type Metric = (typeof METRICS)[number];

interface Numbers {
  calls: number;
  tokens: number;
  input_tokens: number;
  output_tokens: number;
  cache_read_tokens: number;
  cache_write_tokens: number;
  cost_usd: number | null;
  avg_ms: number | null;
  max_ms: number | null;
  turns: number;
}
interface Summary extends Numbers {
  errors: number;
  priced_calls: number;
  unit: "hour" | "day" | "month";
  series: { at: string; calls: number; tokens: number; cost_usd: number }[];
}
interface Group extends Numbers {
  key: string | null;
  name: string | null;
  last_at: string | null;
}
export interface UsageCall {
  id: string;
  source: string;
  kind: string;
  status: string;
  model: string | null;
  agent_id: string | null;
  agent_name: string | null;
  user_id: string | null;
  user_name: string | null;
  process_id: string | null;
  process_name: string | null;
  tokens: number;
  input_tokens: number;
  output_tokens: number;
  cost_usd: number | null;
  num_turns: number | null;
  duration_ms: number | null;
  created_at: string;
  link: string | null;
}
interface Filters {
  process_id: string | null;
  agent_id: string | null;
  user_id: string | null;
  model: string | null;
  source: string | null;
}
const NO_FILTERS: Filters = { process_id: null, agent_id: null, user_id: null, model: null, source: null };

const PERIOD_KEYS = (t: ReturnType<typeof useT>) => (Object.keys(PERIODS) as Period[]).map((p) => ({ value: p as string, label: t(`usage.period.${p}`) }));

const PROCESSES: PickerSource<{ id: string; name: string; folder_id?: string | null }> = { path: "/processes", folderScope: "processes", toItem: (p) => ({ id: p.id, label: p.name, folder_id: p.folder_id }) };
const AGENTS: PickerSource<{ id: string; name: string; role?: string; folder_id?: string | null }> = { path: "/agents", folderScope: "agents", toItem: (a) => ({ id: a.id, label: a.name, detail: a.role, folder_id: a.folder_id }) };

export function formatCost(n: number | null | undefined): string {
  if (n == null) return "—";
  return `$${n.toFixed(n > 0 && n < 0.01 ? 4 : 2)}`;
}

function useNumber() {
  const locale = useLocale();
  return useMemo(() => {
    const lang = locale === "pl" ? "pl-PL" : locale;
    const compact = new Intl.NumberFormat(lang, { notation: "compact", maximumFractionDigits: 1 });
    const whole = new Intl.NumberFormat(lang);
    return { compact: (n: number) => compact.format(n), whole: (n: number) => whole.format(n) };
  }, [locale]);
}

function query(params: Record<string, string | number | null | undefined>): string {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== null && v !== undefined && v !== "") p.set(k, String(v));
  return p.toString();
}

function bucketLabel(at: string, unit: Summary["unit"]): string {
  if (unit === "hour") return at.slice(11, 16);
  if (unit === "day") return `${at.slice(8, 10)}.${at.slice(5, 7)}`;
  return `${at.slice(5, 7)}.${at.slice(0, 4)}`;
}

function Tile({ icon: Icon, label, value, detail }: { icon: LucideIcon; label: string; value: string; detail?: string }) {
  return (
    <div className="rounded-lg border border-border bg-surface p-3">
      <p className="flex items-center gap-1.5 text-xs text-muted">
        <Icon size={14} aria-hidden />
        {label}
      </p>
      <p className="mt-1 text-2xl font-semibold tabular-nums" aria-label={`${label}: ${value}`}>
        {value}
      </p>
      {detail && (
        <p className="truncate text-xs text-muted" title={detail}>
          {detail}
        </p>
      )}
    </div>
  );
}

/** Wykorzystanie AI (administrator): kafelki, wykres w czasie i widoki per proces, agent, użytkownik, model, źródło i wywołanie. */
export function UsagePage() {
  const t = useT();
  const num = useNumber();
  const [params, setParams] = useSearchParams();
  const tab: Tab = TABS.includes(params.get("tab") as Tab) ? (params.get("tab") as Tab) : "process";
  const [period, setPeriod] = useFilterState<Period>("period", "month");
  const [filters, setFilters] = useFilterState<Filters>("filters", NO_FILTERS);
  const [names, setNames] = useFilterState<Partial<Record<keyof Filters, string>>>("names", {});
  const [open, setOpen] = useState(false);
  const [models, setModels] = useState<string[]>([]);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [metric, setMetric] = useState<Metric>("cost");
  const [error, setError] = useState<string | null>(null);
  // „teraz” ustalone przy zmianie okresu: przeładowanie tabel nie przesuwa okna
  const since = useMemo(() => new Date(Date.now() - PERIODS[period] * 86_400_000).toISOString(), [period]);
  const filterQuery = query({ since, ...filters });

  useEffect(() => {
    api<{ items: string[] }>("/usage/models").then((r) => setModels(r.items), () => undefined);
  }, []);
  useEffect(() => {
    const ctrl = new AbortController();
    setError(null);
    api<Summary>(`/usage/summary?${filterQuery}&tz_offset=${new Date().getTimezoneOffset()}`, { signal: ctrl.signal }).then(setSummary, (e: unknown) => {
      if ((e as Error).name !== "AbortError") setError(humanMessage(e));
    });
    return () => ctrl.abort();
  }, [filterQuery]);

  const setFilter = (key: keyof Filters, value: string | null, name?: string) => {
    setFilters((f) => ({ ...f, [key]: value }));
    setNames((n) => ({ ...n, [key]: name }));
  };
  const setTab = (next: Tab) => {
    const p = new URLSearchParams(params);
    p.set("tab", next);
    setParams(p, { replace: true });
  };
  const sourceName = (s: string) => t(`usage.source.${s}`);
  const active: [keyof Filters, string][] = (Object.keys(filters) as (keyof Filters)[])
    .filter((k) => filters[k])
    .map((k) => [k, k === "source" ? sourceName(filters[k] ?? "") : (names[k] ?? t(`usage.filter.${FILTER_LABEL[k]}`))]);
  const priced = summary && summary.priced_calls > 0;
  const metricOf = (b: Summary["series"][number]) => (metric === "cost" ? b.cost_usd : metric === "tokens" ? b.tokens : b.calls);
  const look: ChartLook = { kind: (summary?.series.length ?? 0) > 40 ? "area" : "column", stack: "none", palette: "default", legend: "none", show_values: false, grid: true, x_title: "", y_title: "", target: null, target_label: "" };
  const chartFmt = metric === "cost" ? (n: number) => formatCost(n) : num.compact;

  // ustawienia całego ekranu: listę i stronę zgłasza razem z nimi widok zakładki
  const noMatch = (name: string) => t("view.param.no_match", { name });
  const entity = <S,>(key: "process_id" | "agent_id" | "user_id", source: PickerSource<S>): ListParam => ({
    key,
    label: t(`usage.filter.${FILTER_LABEL[key]}`),
    value: filters[key] ?? "",
    set: (id: string) => setFilter(key, id || null),
    resolve: entityResolver(source, noMatch),
  });
  const screenParams: ListParam[] = [
    { key: "tab", label: t("usage.tabs"), value: tab, set: setTab, options: TABS.map((v) => ({ value: v, label: t(`usage.tab.${v}`) })) },
    { key: "period", label: t("usage.period"), value: period, set: setPeriod, options: PERIOD_KEYS(t) },
    { key: "metric", label: t("usage.chart.metric"), value: metric, set: setMetric, options: METRICS.map((m) => ({ value: m, label: t(`usage.metric.${m}`) })) },
    entity("process_id", PROCESSES),
    entity("agent_id", AGENTS),
    entity("user_id", PERSON_SOURCE),
    { key: "model", label: t("usage.filter.model"), value: filters.model ?? "", set: (v: string) => setFilter("model", v || null, v), options: [{ value: "", label: t("usage.filter.all") }, ...models.map((m) => ({ value: m, label: m }))] },
    { key: "source", label: t("usage.filter.source"), value: filters.source ?? "", set: (v: string) => setFilter("source", v || null), options: [{ value: "", label: t("usage.filter.all") }, ...SOURCES.map((s) => ({ value: s as string, label: sourceName(s) }))] },
  ];

  return (
    <Page title={t("nav.usage")}>
      <div className="flex flex-wrap items-center gap-2">
        <Segmented label={t("usage.period")} value={period} onChange={setPeriod} options={(Object.keys(PERIODS) as Period[]).map((p) => ({ value: p, label: t(`usage.period.${p}`) }))} />
        <button
          type="button"
          aria-expanded={open}
          onClick={() => setOpen(!open)}
          className={`flex min-w-0 max-w-full items-center gap-1.5 rounded-md border px-2.5 py-1.5 text-sm ${active.length ? "border-accent/60 text-accent" : "border-field text-muted hover:text-text"}`}
        >
          <SlidersHorizontal size={14} aria-hidden className="shrink-0" />
          <span className="truncate">{active.length ? `${t("usage.filters")}: ${active.map(([, v]) => v).join(", ")}` : t("usage.filters")}</span>
        </button>
      </div>
      {open && (
        <div role="group" aria-label={t("usage.filters")} className="grid gap-3 rounded-lg border border-border bg-surface p-3 sm:grid-cols-2 lg:grid-cols-3">
          <FilterSlot label={t("usage.filter.process")} value={filters.process_id} name={names.process_id} onClear={() => setFilter("process_id", null)}>
            <PickerChoiceField modalOnly label={t("usage.filter.process")} source={PROCESSES} value={filters.process_id} onChange={(id) => setFilter("process_id", id, undefined)} />
          </FilterSlot>
          <FilterSlot label={t("usage.filter.agent")} value={filters.agent_id} name={names.agent_id} onClear={() => setFilter("agent_id", null)}>
            <PickerChoiceField modalOnly label={t("usage.filter.agent")} source={AGENTS} value={filters.agent_id} onChange={(id) => setFilter("agent_id", id, undefined)} />
          </FilterSlot>
          <FilterSlot label={t("usage.filter.user")} value={filters.user_id} name={names.user_id} onClear={() => setFilter("user_id", null)}>
            <PickerChoiceField modalOnly label={t("usage.filter.user")} source={PERSON_SOURCE} value={filters.user_id} onChange={(id) => setFilter("user_id", id, undefined)} />
          </FilterSlot>
          <div className="space-y-1">
            <span className="block text-sm text-muted">{t("usage.filter.model")}</span>
            <ChoiceField label={t("usage.filter.model")} modal value={filters.model ?? ""} onChange={(v) => setFilter("model", v || null, v)} choices={[{ value: "", label: t("usage.filter.all") }, ...models.map((m) => ({ value: m, label: m }))]} />
          </div>
          <div className="space-y-1">
            <span className="block text-sm text-muted">{t("usage.filter.source")}</span>
            <ChoiceField label={t("usage.filter.source")} modal value={filters.source ?? ""} onChange={(v) => setFilter("source", v || null)} choices={[{ value: "", label: t("usage.filter.all") }, ...SOURCES.map((s) => ({ value: s, label: sourceName(s) }))]} />
          </div>
          {active.length > 0 && (
            <button
              type="button"
              onClick={() => {
                setFilters(NO_FILTERS);
                setNames({});
              }}
              className="inline-flex items-center gap-1 self-end text-xs link"
            >
              <X size={12} aria-hidden />
              {t("usage.filters_clear")}
            </button>
          )}
        </div>
      )}
      {error && <Alert>{error}</Alert>}
      {summary && (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-5">
          <Tile icon={Coins} label={t("usage.tile.cost")} value={priced ? formatCost(summary.cost_usd) : "—"} detail={priced ? (summary.priced_calls < summary.calls ? t("usage.tile.cost_part", { count: summary.priced_calls }) : undefined) : t("usage.tile.cost_none")} />
          <Tile icon={Hash} label={t("usage.tile.tokens")} value={num.compact(summary.tokens)} detail={t("usage.tile.tokens_detail", { input: num.compact(summary.input_tokens), output: num.compact(summary.output_tokens), cache: num.compact(summary.cache_read_tokens + summary.cache_write_tokens) })} />
          <Tile icon={BarChart3} label={t("usage.tile.calls")} value={num.whole(summary.calls)} detail={summary.errors ? t("usage.tile.errors", { count: summary.errors }) : undefined} />
          <Tile icon={Clock} label={t("usage.tile.avg")} value={formatDuration(summary.avg_ms)} detail={summary.turns ? t("usage.tile.turns", { count: num.whole(summary.turns) }) : undefined} />
          <Tile icon={Timer} label={t("usage.tile.max")} value={formatDuration(summary.max_ms)} />
        </div>
      )}
      {summary && summary.calls > 0 && (
        <Card title={t("usage.chart")} icon={BarChart3} actions={<Segmented label={t("usage.chart.metric")} value={metric} onChange={setMetric} options={METRICS.map((m) => ({ value: m, label: t(`usage.metric.${m}`) }))} />}>
          <div className="mx-auto max-w-3xl">
            <Chart points={summary.series.map((b) => ({ label: bucketLabel(b.at, summary.unit), value: metricOf(b) }))} look={look} fmt={chartFmt} label={t("usage.chart")} />
          </div>
        </Card>
      )}
      {summary && summary.calls === 0 && <EmptyState icon={BarChart3} text={t("usage.empty")} />}
      <Tabs<Tab> label={t("usage.tabs")} value={tab} onChange={setTab} items={TABS.map((v) => ({ value: v, label: t(`usage.tab.${v}`), icon: TAB_ICONS[v] }))} />
      {tab === "calls" ? (
        <CallsView filterQuery={filterQuery} screenParams={screenParams} />
      ) : (
        <GroupsView
          by={tab}
          filterQuery={filterQuery}
          screenParams={screenParams}
          onPick={(key, name) => {
            setFilter(FILTER_OF[tab], key, name);
            setTab("calls");
          }}
        />
      )}
    </Page>
  );
}

const TAB_ICONS: Record<Tab, LucideIcon> = { process: Workflow, agent: Bot, user: Users, model: Hash, source: SlidersHorizontal, calls: BarChart3 };
const FILTER_LABEL: Record<keyof Filters, string> = { process_id: "process", agent_id: "agent", user_id: "user", model: "model", source: "source" };
const FILTER_OF: Record<GroupBy, keyof Filters> = { process: "process_id", agent: "agent_id", user: "user_id", model: "model", source: "source" };

function FilterSlot({ label, value, name, onClear, children }: { label: string; value: string | null; name?: string; onClear: () => void; children: ReactNode }) {
  const t = useT();
  return (
    <div className="flex min-w-0 items-end gap-1">
      <div className="min-w-0 flex-1">{children}</div>
      {value && (
        <button type="button" onClick={onClear} aria-label={t("usage.filter.remove", { name: name ?? label })} className="mb-1.5 rounded p-1 text-muted hover:text-text">
          <X size={14} aria-hidden />
        </button>
      )}
    </div>
  );
}

function useRows<T>(path: string, deps: string) {
  const [size, setSize] = usePageSize("rows");
  const [offset, setOffset] = useState(0);
  const [data, setData] = useState<{ items: T[]; total: number } | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => setOffset(0), [deps]);
  const load = useCallback(
    (signal: AbortSignal) =>
      api<{ items: T[]; total: number }>(`${path}&limit=${size}&offset=${offset}`, { signal }).then(setData, (e: unknown) => {
        if ((e as Error).name !== "AbortError") setError(humanMessage(e));
      }),
    [path, size, offset],
  );
  useEffect(() => {
    const ctrl = new AbortController();
    setError(null);
    void load(ctrl.signal);
    return () => ctrl.abort();
  }, [load]);
  return { data, error, size, offset, setOffset, setSize };
}

function SortBar<T extends string>({ value, options, onChange }: { value: T; options: readonly T[]; onChange: (v: T) => void }) {
  const t = useT();
  return <Segmented label={t("usage.sort")} value={value} onChange={onChange} options={options.map((o) => ({ value: o, label: t(`usage.sort.${o}`) }))} />;
}

function Figures({ n }: { n: Pick<Numbers, "cost_usd" | "tokens"> & { calls?: number; duration?: string } }) {
  const t = useT();
  const num = useNumber();
  return (
    <span className="flex flex-wrap justify-end gap-x-4 gap-y-0.5 text-right text-sm tabular-nums">
      <span title={t("usage.sort.cost")}>{formatCost(n.cost_usd)}</span>
      <span title={t("usage.sort.tokens")}>{num.compact(n.tokens)}</span>
      {n.calls !== undefined && <span title={t("usage.sort.calls")}>{t("usage.calls_count", { count: num.whole(n.calls) })}</span>}
      {n.duration && <span title={t("usage.sort.duration")}>{n.duration}</span>}
    </span>
  );
}

const ENTITY_LINK: Partial<Record<GroupBy, (id: string) => string>> = {
  process: (id) => `/processes/${id}`,
  agent: (id) => `/agents/${id}`,
  user: (id) => `/config/users/${id}`,
};

function GroupsView({ by, filterQuery, screenParams, onPick }: { by: GroupBy; filterQuery: string; screenParams: ListParam[]; onPick: (key: string, name: string) => void }) {
  const t = useT();
  const [sort, setSort] = useState<GroupSort>("cost");
  const { data, error, size, offset, setOffset, setSize } = useRows<Group>(`/usage/groups?${filterQuery}&by=${by}&sort=${sort}`, `${filterQuery}|${by}|${sort}`);
  const nameOf = (g: Group) => (by === "source" ? t(`usage.source.${g.key ?? ""}`) : by === "model" ? (g.key ?? "—") : g.key ? (g.name ?? t("usage.no_name")) : t("usage.system"));
  useAssistantList({
    params: [
      ...screenParams,
      { key: "sort", label: t("usage.sort"), value: sort, set: setSort, hint: t("view.param.largest_first"), options: GROUP_SORTS.map((o) => ({ value: o, label: t(`usage.sort.${o}`) })) },
      ...pageParams(t, Math.floor(offset / size) + 1, (p) => setOffset((p - 1) * size), size, (n) => (setSize(n), setOffset(0)), PAGE_SIZES.rows),
    ],
    total: data?.total,
    items: (data?.items ?? []).map((g) => ({ id: g.key ?? "", name: `${nameOf(g)}: ${formatCost(g.cost_usd)}` })),
    ready: data !== null,
  });
  return (
    <div className="space-y-3">
      <SortBar value={sort} options={GROUP_SORTS} onChange={setSort} />
      {error && <Alert>{error}</Alert>}
      {data && data.items.length === 0 && <EmptyState icon={BarChart3} text={t("usage.empty")} />}
      {data && data.items.length > 0 && (
        <ul aria-label={t(`usage.tab.${by}`)} className="divide-y divide-border overflow-hidden rounded-lg border border-border bg-surface">
          {data.items.map((g) => {
            const name = nameOf(g);
            const entity = g.key && g.name ? ENTITY_LINK[by]?.(g.key) : undefined;
            return (
              <li key={g.key ?? "none"} className="grid grid-cols-1 items-center gap-x-4 gap-y-1 px-3 py-2.5 sm:grid-cols-[minmax(0,1fr)_auto]">
                <span className="min-w-0">
                  {g.key ? (
                    <button type="button" onClick={() => onPick(g.key ?? "", name)} aria-label={t("usage.show_calls", { name })} className="block max-w-full truncate text-left text-sm font-medium link">
                      {name}
                    </button>
                  ) : (
                    <span className="block truncate text-sm font-medium">{name}</span>
                  )}
                  <span className="block truncate text-xs text-muted">
                    {t("usage.avg_max", { avg: formatDuration(g.avg_ms), max: formatDuration(g.max_ms) })}
                    {entity && (
                      <>
                        {" · "}
                        <Link to={entity} className="link" aria-label={t("usage.open", { name })}>
                          {t("usage.open_short")}
                        </Link>
                      </>
                    )}
                  </span>
                </span>
                <Figures n={g} />
              </li>
            );
          })}
        </ul>
      )}
      {data && <Pagination top kind="rows" label={t("usage.pages")} page={Math.floor(offset / size) + 1} size={size} total={data.total} onPage={(p) => setOffset((p - 1) * size)} onSize={(n) => (setSize(n), setOffset(0))} />}
    </div>
  );
}

function CallsView({ filterQuery, screenParams }: { filterQuery: string; screenParams: ListParam[] }) {
  const t = useT();
  const [sort, setSort] = useState<CallSort>("created");
  const { data, error, size, offset, setOffset, setSize } = useRows<UsageCall>(`/usage/calls?${filterQuery}&sort=${sort}`, `${filterQuery}|${sort}`);
  useAssistantList({
    params: [
      ...screenParams,
      { key: "sort", label: t("usage.sort"), value: sort, set: setSort, hint: t("view.param.largest_first"), options: CALL_SORTS.map((o) => ({ value: o, label: t(`usage.sort.${o}`) })) },
      ...pageParams(t, Math.floor(offset / size) + 1, (p) => setOffset((p - 1) * size), size, (n) => (setSize(n), setOffset(0)), PAGE_SIZES.rows),
    ],
    total: data?.total,
    items: (data?.items ?? []).map((c) => ({ id: c.id, name: `${c.agent_name ?? c.process_name ?? t(`usage.source.${c.source}`)}: ${formatCost(c.cost_usd)}` })),
    ready: data !== null,
  });
  return (
    <div className="space-y-3">
      <SortBar value={sort} options={CALL_SORTS} onChange={setSort} />
      {error && <Alert>{error}</Alert>}
      {data && data.items.length === 0 && <EmptyState icon={BarChart3} text={t("usage.empty")} />}
      {data && data.items.length > 0 && (
        <ul aria-label={t("usage.tab.calls")} className="divide-y divide-border overflow-hidden rounded-lg border border-border bg-surface">
          {data.items.map((c) => {
            const title = c.agent_name ?? c.process_name ?? t(`usage.source.${c.source}`);
            const detail = [
              formatTime(c.created_at),
              c.process_name && c.agent_name ? c.process_name : "",
              c.user_name ?? (c.user_id ? "" : t("usage.system")),
              c.model ?? "",
              c.num_turns ? t("usage.turns", { count: c.num_turns }) : "",
              c.status !== "succeeded" ? t(`usage.status.${c.status}`) : "",
            ].filter(Boolean);
            const body = (
              <>
                <span className="min-w-0">
                  <span className="flex min-w-0 items-center gap-2">
                    <span className="truncate text-sm font-medium">{title}</span>
                    {title !== t(`usage.source.${c.source}`) && <span className="shrink-0 rounded-full bg-raised px-2 py-0.5 text-xs text-muted">{t(`usage.source.${c.source}`)}</span>}
                  </span>
                  <span className="block truncate text-xs text-muted">{detail.join(" · ")}</span>
                </span>
                <Figures n={{ ...c, duration: formatDuration(c.duration_ms) }} />
              </>
            );
            const cls = "grid grid-cols-1 items-center gap-x-4 gap-y-1 px-3 py-2.5 sm:grid-cols-[minmax(0,1fr)_auto]";
            return (
              <li key={c.id}>
                {c.link ? (
                  <Link to={c.link} aria-label={t("usage.open", { name: title })} className={`${cls} hover:bg-raised`}>
                    {body}
                  </Link>
                ) : (
                  <div className={cls}>{body}</div>
                )}
              </li>
            );
          })}
        </ul>
      )}
      {data && <Pagination top kind="rows" label={t("usage.pages")} page={Math.floor(offset / size) + 1} size={size} total={data.total} onPage={(p) => setOffset((p - 1) * size)} onSize={(n) => (setSize(n), setOffset(0))} />}
    </div>
  );
}
