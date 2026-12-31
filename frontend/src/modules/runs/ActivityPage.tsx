// SPDX-License-Identifier: LicenseRef-ABPM
import { CircleAlert, CircleCheck, CircleOff, Hourglass, Loader2, Sparkles, SlidersHorizontal } from "lucide-react";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useAddons } from "@/modules/addons";
import { Alert, Button, EmptyState, Page, PAGE_SIZES, Pagination, Segmented, usePageSize } from "@/modules/design_system";
import { LiveBoard } from "@/modules/live";
import { useAccess } from "@/modules/shell";
import { api, humanMessage } from "@/shared/api";
import { pageParams, useAssistantList } from "@/shared/assistantList";
import { hasKey, useT } from "@/shared/i18n";
import { isRunBoundary, useLiveReload } from "@/shared/live";
import { formatWait } from "./runsFormat";
import { savedLocally } from "@/shared/saveStatus";
import { useFilterState } from "@/shared/filterState";

/** Jeden wiersz dziennika: przebieg agenta (`run`) albo krótkie wywołanie AI bez agenta (`call`). */
export interface ActivityItem {
  id: string;
  source: "run" | "call";
  kind: string;
  status: string;
  agent_id: string | null;
  agent_name: string | null;
  runtime: string | null;
  model: string | null;
  created_at: string;
  finished_at: string | null;
  duration_ms: number | null;
  cost_usd: number | null;
  error: string | null;
  context_ref: string | null;
  context_name?: string | null;
  conversation_id: string | null;
}

interface QueueItem {
  id: string;
  agent_id: string;
  agent_name: string | null;
  status: string;
  waiting_ms: number;
  position: number | null;
  model: string | null;
  runtime: string | null;
  kind: string;
  context_ref: string | null;
  conversation_id: string | null;
}

export interface Queue {
  limit: number;
  running: QueueItem[];
  queued: QueueItem[];
  running_total: number;
  queued_total: number;
}

const POLL_MS = 3000;
/** Gdy strumień na żywo działa, odpytywanie jest tylko siatką bezpieczeństwa. */
const LIVE_POLL_MS = 15000;
const VIEW_KEY = "abpm.log.view";
const VIEWS = ["list", "sea"] as const;
type View = (typeof VIEWS)[number];
const asView = (v: string | null): View | null => (VIEWS as readonly string[]).includes(v ?? "") ? (v as View) : null;
/** Zapamiętany wybór między wejściami (źródłem prawdy jest `?view=` w adresie). */
const storedView = (): View => {
  try {
    return asView(localStorage.getItem(VIEW_KEY)) ?? "list";
  } catch {
    return "list";
  }
};

/** Grupy rodzajów w filtrze, dla osób nietechnicznych: po co AI pracowało. */
const GROUPS = {
  all: "",
  process: "process,process_ai",
  chat: "chat",
  repair: "repair",
  assist: "text_assist,designer,page_style",
  relations: "relations",
  other: "agent,delegation",
} as const;
type Group = keyof typeof GROUPS;
type Outcome = "all" | "succeeded" | "failed" | "cancelled";
const RUNTIMES = ["claude-cli", "openai-compatible", "copilot-cli", "cursor-cli"] as const;

/** Gdzie prowadzi wiersz: przebieg procesu, rozmowa albo agent. Krótkie wywołania bez kontekstu nie mają linku. */
export function linkOf(i: { kind: string; agent_id: string | null; context_ref: string | null; conversation_id: string | null }): string | null {
  if ((i.kind === "process" || i.kind === "process_ai") && i.context_ref) return `/runs/${i.context_ref}`;
  if (i.kind === "chat" && i.agent_id && i.conversation_id) return `/agents/${i.agent_id}/chat/${i.conversation_id}`;
  return i.agent_id ? `/agents/${i.agent_id}` : null;
}

const STATUS_ICON: Record<string, { icon: typeof CircleCheck; tone: string }> = {
  succeeded: { icon: CircleCheck, tone: "text-success" },
  failed: { icon: CircleAlert, tone: "text-danger" },
  timeout: { icon: CircleAlert, tone: "text-danger" },
  cancelled: { icon: CircleOff, tone: "text-muted" },
  running: { icon: Loader2, tone: "text-accent motion-safe:animate-spin" },
  queued: { icon: Hourglass, tone: "text-muted" },
};

/** Nazwa rodzaju wpisu. Dodatek bez własnego tekstu w platformie pokazuje się swoją nazwą. */
function useKindLabel() {
  const t = useT();
  const { installed, disabled } = useAddons();
  return (kind: string) => {
    const key = `log.kind.${kind}`;
    if (hasKey(key) || !kind.startsWith("addon_")) return t(key);
    const id = kind.slice("addon_".length);
    return [...installed, ...disabled].find((a) => a.id === id)?.name ?? id;
  };
}

function Row({ to, lead, title, kind, detail, right }: { to: string | null; lead: ReactNode; title: string; kind: string | null; detail: string; right: string }) {
  const kindLabel = useKindLabel();
  const { canOpen } = useAccess();
  const body = (
    <>
      <span className="flex justify-center">{lead}</span>
      <span className="min-w-0">
        <span className="flex min-w-0 items-center gap-2">
          <span className="truncate text-sm font-medium">{title}</span>
          {kind && <span className="shrink-0 rounded-full bg-raised px-2 py-0.5 text-xs text-muted">{kindLabel(kind)}</span>}
        </span>
        {detail && <span className="block truncate text-xs text-muted">{detail}</span>}
      </span>
      <span className="col-start-2 text-xs text-muted sm:col-start-auto sm:text-right">{right}</span>
    </>
  );
  const cls = "grid grid-cols-[2rem_minmax(0,1fr)] items-center gap-x-3 px-3 py-2 sm:grid-cols-[2rem_minmax(0,1fr)_auto]";
  return (
    <li>
      {to && canOpen(to) ? (
        <Link to={to} className={`${cls} hover:bg-raised`}>
          {body}
        </Link>
      ) : (
        <div className={cls}>{body}</div>
      )}
    </li>
  );
}

/** Wykonawca i model po ludzku: „Claude CLI · sonnet”. */
function engine(t: ReturnType<typeof useT>, runtime: string | null, model: string | null): string {
  const name = runtime ? (RUNTIMES as readonly string[]).includes(runtime) ? t(`agent.runtime.${runtime}`) : runtime : "";
  return [name, model].filter(Boolean).join(" · ");
}

/** Miejsca w puli: zajęte przez trwające zadania i wolne (limit z Ustawień). */
function Slots({ used, limit }: { used: number; limit: number }) {
  const t = useT();
  const shown = Math.min(limit, 32);
  return (
    <div className="flex flex-wrap items-center gap-3 rounded-lg border border-border bg-surface px-4 py-3">
      <ul aria-label={t("queue.slots")} className="flex flex-wrap gap-1.5">
        {Array.from({ length: shown }, (_, i) => (
          <li key={i} className={`h-4 w-4 rounded ${i < used ? "bg-accent motion-safe:animate-pulse" : "border border-border bg-raised"}`} />
        ))}
      </ul>
      <span className="text-sm text-muted">{t("queue.slots_used", { used, limit })}</span>
    </div>
  );
}

/** Co AI robi teraz: pula miejsc, trwające i czekające zadania. */
function NowSection({ queue }: { queue: Queue }) {
  const t = useT();
  const none = queue.running.length + queue.queued.length === 0;
  return (
    <section aria-label={t("log.now")} className="flex flex-col gap-2">
      <h2 className="text-sm font-semibold">
        {t("log.now")} <span className="font-normal text-muted">({queue.running_total + queue.queued_total})</span>
      </h2>
      <Slots used={queue.running_total} limit={queue.limit} />
      {none ? (
        <EmptyState icon={Sparkles} text={t("log.now_empty")} />
      ) : (
        <ul className="max-h-96 divide-y divide-border overflow-y-auto overflow-x-hidden rounded-lg border border-border bg-surface">
          {[...queue.running, ...queue.queued].map((r) => (
            <Row
              key={r.id}
              to={linkOf(r)}
              lead={
                r.status === "running" ? (
                  <Loader2 size={16} aria-hidden className="text-accent motion-safe:animate-spin" />
                ) : (
                  <span className="flex items-center gap-1 text-xs font-medium text-muted">
                    <Hourglass size={14} aria-hidden />
                    {r.position}
                  </span>
                )
              }
              title={r.agent_name ?? t("log.agent_unknown")}
              kind={r.agent_name ? r.kind : null}
              detail={engine(t, r.runtime, r.model)}
              right={t(r.status === "running" ? "queue.running_for" : "queue.waiting", { time: formatWait(r.waiting_ms) })}
            />
          ))}
        </ul>
      )}
    </section>
  );
}

/**
 * Dziennik na żywo: wszystko, co robi AI, w jednym miejscu. Widok „Lista” to bieżąca praca i historia z filtrami
 * (procesy, rozmowy, naprawy, pomoc przy tekście, każdy wykonawca), stronicowana po 50; widok „Zatoka” to żywa mapa tej pracy.
 */
export function ActivityPage() {
  const kindLabel = useKindLabel();
  const t = useT();
  const [params, setParams] = useSearchParams();
  const view = asView(params.get("view")) ?? storedView();
  const changeView = (v: View) => {
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        next.set("view", v);
        return next;
      },
      { replace: true },
    );
    try {
      localStorage.setItem(VIEW_KEY, v);
      savedLocally();
    } catch {
      /* preferencja tylko na tę sesję */
    }
  };

  const [queue, setQueue] = useState<Queue | null>(null);
  const [items, setItems] = useState<ActivityItem[] | null>(null);
  const [total, setTotal] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [group, setGroup] = useFilterState<Group>("group", "all");
  const [outcome, setOutcome] = useFilterState<Outcome>("outcome", "all");
  const [runtime, setRuntime] = useFilterState("runtime", "");
  const [more, setMore] = useFilterState("filtersOpen", false);
  const [offset, setOffset] = useState(0);
  const [size, setSize] = usePageSize("rows");
  const activeFilters = Number(outcome !== "all") + Number(runtime !== "");

  // zmiana filtra wraca na pierwszą stronę
  useEffect(() => setOffset(0), [group, outcome, runtime]);

  const fetchFeed = useCallback(() => {
    const query = new URLSearchParams({ limit: String(size), offset: String(offset) });
    if (GROUPS[group]) query.set("kind", GROUPS[group]);
    if (outcome !== "all") query.set("status", outcome);
    if (runtime) query.set("runtime", runtime);
    return api<{ items: ActivityItem[]; total: number }>(`/runs/activity?${query}`);
  }, [group, outcome, runtime, offset, size]);

  const loadRef = useRef<() => void>(() => undefined);
  const live = useLiveReload(isRunBoundary, () => loadRef.current());

  // Zatoka ma własny strumień: lista nie jest wtedy potrzebna ani odpytywana
  const needList = view === "list";
  useEffect(() => {
    if (!needList) return;
    let alive = true;
    const load = () => {
      if (document.visibilityState === "hidden") return;
      // bieżąca praca i historia ładują się osobno: awaria jednej nie chowa drugiej
      api<Queue>("/runs/queue").then(
        (q) => alive && (setQueue(q), setError(null)),
        (e: unknown) => alive && setError(humanMessage(e)),
      );
      fetchFeed().then(
        (feed) => alive && (setItems(feed.items), setTotal(feed.total), setError(null)),
        (e: unknown) => alive && setError(humanMessage(e)),
      );
    };
    loadRef.current = load;
    load();
    const timer = setInterval(load, live ? LIVE_POLL_MS : POLL_MS);
    document.addEventListener("visibilitychange", load);
    return () => {
      alive = false;
      clearInterval(timer);
      document.removeEventListener("visibilitychange", load);
    };
  }, [live, needList, fetchFeed]);

  useAssistantList({
    params: [
      { key: "tab", label: t("log.view"), value: view, set: changeView, options: [{ value: "list", label: t("log.view.list") }, { value: "sea", label: t("nav.live") }] },
      { key: "kind", label: t("log.filter.kind"), value: group, set: setGroup, options: (Object.keys(GROUPS) as Group[]).map((g) => ({ value: g, label: t(`log.group.${g}`) })) },
      { key: "outcome", label: t("log.filter.outcome"), value: outcome, set: setOutcome, options: (["all", "succeeded", "failed", "cancelled"] as Outcome[]).map((o) => ({ value: o, label: t(`log.outcome.${o}`) })) },
      { key: "runtime", label: t("log.filter.runtime"), value: runtime, set: setRuntime, options: [{ value: "", label: t("log.runtime.all") }, ...RUNTIMES.map((r) => ({ value: r as string, label: t(`agent.runtime.${r}`) }))] },
      ...pageParams(t, Math.floor(offset / size) + 1, (p) => setOffset((p - 1) * size), size, (n) => (setSize(n), setOffset(0)), PAGE_SIZES.rows),
    ],
    total,
    // same nazwy agentów: treść błędów i kontekstów zostaje na ekranie
    items: (items ?? []).map((i) => ({ id: i.id, name: `${i.agent_name ?? kindLabel(i.kind)} (${t(`queue.status.${i.status}`)})` })),
    ready: items !== null,
  });

  return (
    <Page title={t("nav.log")}>
      {error && <Alert>{error}</Alert>}
      <Segmented
        label={t("log.view")}
        value={view}
        onChange={changeView}
        options={[
          { value: "list", label: t("log.view.list") },
          { value: "sea", label: t("nav.live") },
        ]}
      />
      {view === "sea" && <LiveBoard />}
      {view === "list" && queue && <NowSection queue={queue} />}
      {view === "list" && (
        <section aria-label={t("log.history")} className="flex flex-col gap-3">
          <h2 className="text-sm font-semibold">{t("log.history")}</h2>
          <div className="flex flex-wrap items-center gap-3">
            <Segmented
              label={t("log.filter.kind")}
              value={group}
              onChange={setGroup}
              options={(Object.keys(GROUPS) as Group[]).map((g) => ({ value: g, label: t(`log.group.${g}`) }))}
            />
            <Button variant="ghost" aria-expanded={more} onClick={() => setMore((m) => !m)}>
              <SlidersHorizontal size={14} aria-hidden />
              {activeFilters > 0 ? t("log.filters_active", { count: activeFilters }) : t("log.filters")}
            </Button>
          </div>
          {more && (
            <div className="flex flex-wrap items-center gap-4 rounded-lg border border-border bg-surface px-3 py-2">
              <div className="flex items-center gap-2 text-sm">
                <span className="text-muted">{t("log.filter.outcome")}</span>
                <Segmented
                  label={t("log.filter.outcome")}
                  value={outcome}
                  onChange={setOutcome}
                  options={(["all", "succeeded", "failed", "cancelled"] as Outcome[]).map((o) => ({ value: o, label: t(`log.outcome.${o}`) }))}
                />
              </div>
              <div className="flex items-center gap-2 text-sm">
                <span className="text-muted">{t("log.filter.runtime")}</span>
                <Segmented
                  label={t("log.filter.runtime")}
                  value={runtime}
                  onChange={setRuntime}
                  options={[{ value: "", label: t("log.runtime.all") }, ...RUNTIMES.map((r) => ({ value: r as string, label: t(`agent.runtime.${r}`) }))]}
                />
              </div>
            </div>
          )}
          {items && items.length === 0 && <EmptyState icon={Sparkles} text={t(group === "all" && activeFilters === 0 ? "log.history_empty" : "log.history_empty_filtered")} />}
          {items && items.length > 0 && (
            <ul aria-label={t("log.history")} className="divide-y divide-border overflow-hidden rounded-lg border border-border bg-surface">
              {items.map((i) => {
                const mark = STATUS_ICON[i.status] ?? { icon: CircleOff, tone: "text-muted" };
                const Icon = mark.icon;
                const detail = [
                  i.context_name ? t("log.process", { name: i.context_name }) : "",
                  i.error ?? t(`queue.status.${i.status}`),
                  engine(t, i.runtime, i.model),
                  i.duration_ms !== null ? t("log.took", { time: formatWait(i.duration_ms) }) : "",
                  i.cost_usd ? t("log.cost", { cost: i.cost_usd.toFixed(2) }) : "",
                ]
                  .filter(Boolean)
                  .join(" · ");
                return (
                  <Row
                    key={`${i.source}-${i.id}`}
                    to={linkOf(i)}
                    lead={<Icon size={16} aria-label={t(`queue.status.${i.status}`)} className={mark.tone} />}
                    title={i.agent_name ?? kindLabel(i.kind)}
                    kind={i.agent_name ? i.kind : null}
                    detail={detail}
                    right={new Date(i.created_at).toLocaleString("pl-PL", { dateStyle: "short", timeStyle: "short" })}
                  />
                );
              })}
            </ul>
          )}
          {items && <Pagination top kind="rows" label={t("log.pages")} page={Math.floor(offset / size) + 1} size={size} total={total} onPage={(p) => setOffset((p - 1) * size)} onSize={(n) => (setSize(n), setOffset(0))} />}
        </section>
      )}
    </Page>
  );
}
