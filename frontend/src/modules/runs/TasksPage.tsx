// SPDX-License-Identifier: LicenseRef-ABPM
import { ClipboardCheck, ExternalLink, Route } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Alert, Button, Card, EmptyState, FilterBar, Page } from "@/modules/design_system";
import { useAccess } from "@/modules/shell";
import { api, humanMessage } from "@/shared/api";
import { searchParam, useAssistantList } from "@/shared/assistantList";
import { useT } from "@/shared/i18n";
import { useElementLive } from "@/shared/live";
import { TasksTabs } from "./ResultsPages";
import type { Kept } from "./keep";
import { repairMeta } from "./RepairTask";
import { FOLLOW_POLL_MS, FollowBar, RunWaiting } from "./RunFollow";
import { formatTime } from "./runsFormat";
import { TaskForm } from "./TaskForm";
import { TaskGroupsCard, useTaskGroups } from "./TaskGroups";
import { QUEUE_PAGE, TasksQueue } from "./TasksQueue";
import type { HumanTask } from "./runsApi";
import { savedLocally } from "@/shared/saveStatus";
import { useFilterState } from "@/shared/filterState";
import { joinValues, splitValues } from "@/shared/filterValues";

/** Zadanie naprawy startu albo zmiany procesu prowadzi do procesu, reszta do przebiegu. */
function TaskLink({ task }: { task: HumanTask }) {
  const t = useT();
  const meta = repairMeta(task);
  const { canOpen } = useAccess();
  const toProcess = task.kind === "repair_process" || (task.kind === "repair" && meta?.kind === "start");
  const to = toProcess ? (meta?.process_id && canOpen(`/processes/${meta.process_id}`) ? `/processes/${meta.process_id}` : null) : `/runs/${task.run_id}`;
  if (!to) return null;
  const label = t(toProcess ? "task.open_process" : "task.open_run");
  return (
    <Link to={to} aria-label={label} title={label} className="inline-flex items-center rounded-md px-2 py-1.5 text-muted hover:bg-raised hover:text-fg">
      <ExternalLink size={16} aria-hidden />
    </Link>
  );
}

const ORDER_KEY = "tasks.order";
/** dla czatu na ekranie: zadania bez nazwy procesu */
const NO_NAME = "-";
const SEARCH_DELAY_MS = 250;
type Order = "oldest" | "newest";

interface TasksReply {
  items: HumanTask[];
  total?: number;
  offset?: number;
  processes?: { name: string; count: number }[];
  total_all?: number;
}

/** Strona kolejki z serwera. `asked` = wskazane zadanie, dla którego pytaliśmy (starsza odpowiedź nic o nim nie mówi). */
interface TaskPage {
  items: HumanTask[];
  total: number;
  offset: number;
  processes: { name: string; count: number }[];
  totalAll: number;
  asked: string | null;
}

function countByProcess(items: HumanTask[]) {
  const counts = new Map<string, number>();
  for (const i of items) counts.set(i.process_name ?? "", (counts.get(i.process_name ?? "") ?? 0) + 1);
  return [...counts].map(([name, count]) => ({ name, count })).sort((a, b) => b.count - a.count || a.name.localeCompare(b.name, "pl"));
}

/**
 * Skrzynka zadań człowieka: pytania agentów, wyniki do akceptacji i zadania manualne ze wszystkich przebiegów.
 * Otwarte jest zawsze jedno zadanie (adres `?task=`), reszta czeka w kolejce nad nim.
 */
export function TasksPage() {
  const t = useT();
  const [data, setData] = useState<TaskPage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [unread, setUnread] = useState(0);
  const [groups, loadGroups] = useTaskGroups();
  const [order, setOrder] = useState<Order>(() => (localStorage.getItem(ORDER_KEY) === "newest" ? "newest" : "oldest"));
  const [query, setQuery] = useFilterState("query", "");
  const [needle, setNeedle] = useState(() => query.trim());
  /** wybrane procesy (pusta nazwa: zadania bez procesu); pusta lista: wszystkie */
  const [processes, setProcesses] = useFilterState<string[]>("processes", []);
  const [kept] = useState<Kept>(() => new Map());
  const [params, setParams] = useSearchParams();
  const selected = params.get("task");
  // tryb procesu: widać tylko zadania jednego przebiegu, a między nimi ośmiornica czeka na kolejne
  const followRun = params.get("run");
  useEffect(() => {
    const timer = setTimeout(() => setNeedle(query.trim()), SEARCH_DELAY_MS);
    return () => clearTimeout(timer);
  }, [query]);
  const held = useRef<HumanTask | null>(null);
  /** przesunięcie ostatnio pokazanej strony: gdy wskazane zadanie znika, zostajemy w tym samym miejscu */
  const offset = useRef(0);
  const request = useRef(0);
  const fetchPage = useCallback(
    (from: number, around: string | null) => {
      const q = new URLSearchParams({ order, limit: String(QUEUE_PAGE) });
      if (followRun) q.set("run_id", followRun);
      else {
        if (needle) q.set("q", needle);
        for (const name of processes) q.append("process", name);
      }
      if (from > 0) q.set("offset", String(from));
      if (around) q.set("around", around);
      return api<TasksReply>(`/tasks?${q}`);
    },
    [order, needle, processes, followRun],
  );
  const show = useCallback(
    (r: TasksReply, asked: string | null) => {
      const items = followRun ? r.items.filter((i) => i.run_id === followRun) : r.items;
      const total = r.total ?? items.length;
      offset.current = r.offset ?? 0;
      setData({ items, total, offset: offset.current, processes: r.processes ?? countByProcess(r.items), totalAll: r.total_all ?? Math.max(total, r.items.length), asked });
    },
    [followRun],
  );
  // po zmianie szukania, filtra albo kolejności zaczynamy od początku listy (wskazane zadanie zostaje, jeśli pasuje)
  const filters = JSON.stringify([order, needle, processes, followRun]);
  const shownFilters = useRef(filters);
  const [lastAt, setLastAt] = useState(0);
  // wejście z linku do zadania: zapamiętany filtr nie może go schować
  const linked = useRef(selected);
  const load = useCallback(() => {
    void api<{ unread: number }>("/results?limit=1").then((r) => setUnread(r.unread), () => undefined);
    const mine = ++request.current;
    const changed = shownFilters.current !== filters;
    return fetchPage(changed ? 0 : offset.current, selected).then(
      (r) => {
        if (mine !== request.current) return;
        const wanted = linked.current;
        linked.current = null;
        if (wanted && (needle || processes.length > 0) && !r.items.some((i) => i.id === wanted)) {
          setQuery("");
          setNeedle("");
          setProcesses([]);
          return;
        }
        if (changed) {
          shownFilters.current = filters;
          held.current = null;
          setLastAt(0);
        }
        show(r, selected);
      },
      (e: unknown) => setError(humanMessage(e)),
    );
  }, [fetchPage, show, selected, filters, needle, processes, setQuery, setProcesses]);
  useEffect(() => {
    void load();
    const timer = setInterval(() => void load(), followRun ? FOLLOW_POLL_MS : 5000);
    return () => clearInterval(timer);
  }, [load, followRun]);
  // ktoś przyjął, zamknął albo dodał zadanie: lista odświeża się od razu, bez czekania na kolejne pytanie
  useElementLive("task", null, () => void load());
  /** zadania, w których coś wpisano: zamknięte przez kogoś innego zostają na ekranie */
  const typed = useRef(new Set<string>());
  /** miejsce w nagłówku karty na ikony zadania */
  const [slot, setSlot] = useState<HTMLSpanElement | null>(null);

  const select = useCallback(
    (id: string) =>
      setParams(
        (p) => {
          p.set("task", id);
          return p;
        },
        { replace: true },
      ),
    [setParams],
  );
  const follow = useCallback(
    (runId: string | null) =>
      setParams(
        (p) => {
          if (runId) p.set("run", runId);
          else p.delete("run");
          p.delete("task");
          return p;
        },
        { replace: true },
      ),
    [setParams],
  );

  const items = data?.items ?? null;
  const filtered = items ?? [];
  // zadania wybranego procesu się skończyły: filtr nie ma już czego pokazać
  if (data) {
    const known = processes.filter((name) => data.processes.some((p) => p.name === name));
    if (known.length !== processes.length) setProcesses(known);
  }
  // nazwa śledzonego procesu: z jego zadań (zapamiętana, gdy chwilowo żadnego nie ma)
  const [followName, setFollowName] = useState("");
  const runName = filtered[0]?.process_name ?? "";
  if (followRun && runName && runName !== followName) setFollowName(runName);
  // po wysłaniu odpowiedzi zadanie znika, a na jego miejsce wchodzi następne z tej samej pozycji
  const at = filtered.findIndex((i) => i.id === selected);
  if (at >= 0 && at !== lastAt) setLastAt(at);
  // strona jeszcze nie odpowiada wskazanemu zadaniu (np. przeskok do innego): nie podmieniamy go na inne
  const stale = !!selected && at < 0 && data?.asked !== selected;
  const gone = !!selected && !!items && !stale && held.current?.id === selected && typed.current.has(selected) && at < 0;
  const current = gone ? held.current! : stale ? undefined : filtered[at >= 0 ? at : Math.min(lastAt, filtered.length - 1)];
  if (!stale) held.current = current ?? null;
  // wybrane zadanie trafia do adresu, żeby nowe w kolejce nie podmieniło formularza pod ręką
  useEffect(() => {
    if (current && current.id !== selected) select(current.id);
  }, [current, selected, select]);

  const next = () => {
    typed.current.delete(current!.id);
    held.current = null;
    setParams(
      (p) => {
        p.delete("task");
        return p;
      },
      { replace: true },
    );
  };
  const goneNotice = gone && (
    <Alert>
      <span className="flex flex-wrap items-center gap-2">
        <span>{t("claim.gone")}</span>
        <Button onClick={next}>{t("claim.next")}</Button>
      </span>
    </Alert>
  );
  const answered = () => {
    typed.current.delete(current!.id);
    void load();
  };
  const mark = () => void typed.current.add(current!.id);
  const sameRun = current?.same_run;
  /** poprzednie i następne zadanie, także przez granicę strony */
  const step = (by: 1 | -1) => {
    const near = filtered[at + by];
    if (near) return select(near.id);
    const from = (data?.offset ?? 0) + (by > 0 ? filtered.length : -QUEUE_PAGE);
    const mine = ++request.current;
    void fetchPage(Math.max(from, 0), null).then(
      (r) => {
        const target = r.items[by > 0 ? 0 : r.items.length - 1];
        if (mine !== request.current || !target) return;
        show(r, target.id);
        select(target.id);
      },
      (e: unknown) => setError(humanMessage(e)),
    );
  };

  useAssistantList({
    params: followRun
      ? []
      : [
          searchParam(t, query, setQuery),
          {
            key: "order",
            label: t("tasks.queue.order"),
            value: order,
            set: (v: Order) => {
              localStorage.setItem(ORDER_KEY, v);
              savedLocally();
              setOrder(v);
            },
            options: (["oldest", "newest"] as const).map((v) => ({ value: v, label: t(`tasks.queue.order.${v}`) })),
          },
          !!data?.processes.length && { key: "process", label: t("run.filter_process"), multi: true, value: joinValues(processes.map((n) => n || NO_NAME)) || "*", set: (v: string) => setProcesses(splitValues(v).filter((n) => n !== "*").map((n) => (n === NO_NAME ? "" : n))), options: [{ value: "*", label: t("run.filter_process_all") }, ...data.processes.map((p) => ({ value: p.name || NO_NAME, label: p.name || t("results.no_process") }))] },
          filtered.length > 0 && { key: "task", label: t("view.param.task"), value: current?.id ?? "", set: select, options: filtered.map((i) => ({ value: i.id, label: i.title })) },
        ],
    total: data?.total,
    items: filtered.map((i) => ({ id: i.id, name: i.title })),
    open: "/tasks?task={id}",
    ready: items !== null && needle === query.trim(),
  });

  if (followRun) {
    const others = data ? Math.max(data.totalAll - data.total, 0) : 0;
    return (
      <Page title={t("nav.tasks")}>
        <TasksTabs current="open" unread={unread} />
        {error && <Alert>{error}</Alert>}
        <FollowBar name={followName || t("tasks.follow.this_process")} onExit={() => follow(null)} />
        {items && !current && <RunWaiting runId={followRun} others={others} onExit={() => follow(null)} />}
        {current && (
          <div key={current.id} className="animate-fade-in motion-reduce:animate-none">
            <Card
              title={current.title}
              actions={
                <>
                  <span ref={setSlot} className="contents" />
                  <TaskLink task={current} />
                </>
              }
            >
              <p className="text-xs text-muted">{[current.process_name, formatTime(current.created_at)].filter(Boolean).join(" · ")}</p>
              {goneNotice}
              <div onInputCapture={mark}>
                <TaskForm task={current} onDone={answered} kept={kept} slot={slot} />
              </div>
            </Card>
          </div>
        )}
      </Page>
    );
  }

  return (
    <Page title={t("nav.tasks")}>
      {(groups.length > 0 || !(data && data.totalAll > 1 && current)) && <TasksTabs current="open" unread={unread} />}
      {error && <Alert>{error}</Alert>}
      <TaskGroupsCard groups={groups} />
      {data && data.totalAll === 0 && !current && <EmptyState icon={ClipboardCheck} text={t("empty.tasks")} />}
      {data && data.totalAll > 1 && current && !gone && (
        <TasksQueue
          lead={groups.length > 0 ? undefined : <TasksTabs current="open" unread={unread} />}
          query={query}
          onQuery={setQuery}
          order={order}
          onOrder={(v) => {
            localStorage.setItem(ORDER_KEY, v);
            savedLocally();
            setOrder(v);
          }}
          items={filtered}
          offset={data.offset}
          total={data.total}
          loadPage={(from) => fetchPage(from, null).then((r) => r.items)}
          onStep={step}
          current={current}
          onSelect={select}
          processes={data.processes}
          selected={processes}
          onSelected={setProcesses}
        />
      )}
      {data && data.totalAll > 1 && !current && <FilterBar search={query} onSearch={setQuery} searchLabel={t("tasks.queue.search")} label={t("filters.title")} active={[]} />}
      {data && data.totalAll > 0 && !current && !stale && <EmptyState icon={ClipboardCheck} text={t("tasks.queue.no_match")} />}
      {current && (
        <Card
          key={current.id}
          title={current.title}
          actions={
            <>
              <span ref={setSlot} className="contents" />
              {current.run_id && current.kind === "manual" && current.in_loop && (
                <Button variant="ghost" aria-label={t("tasks.follow.start")} title={t("tasks.follow.start")} onClick={() => follow(current.run_id)}>
                  <Route size={16} aria-hidden />
                </Button>
              )}
              <TaskLink task={current} />
            </>
          }
        >
          <div className="flex flex-wrap items-baseline gap-x-3 gap-y-0.5 text-xs text-muted">
            <span>{[current.process_name, formatTime(current.created_at)].filter(Boolean).join(" · ")}</span>
            {sameRun && (
              <button
                type="button"
                className="text-xs link"
                onClick={() => {
                  setQuery("");
                  setProcesses([]);
                  select(sameRun.id);
                }}
              >
                {t("tasks.queue.same_run", { count: sameRun.count })}
              </button>
            )}
          </div>
          {goneNotice}
          <div onInputCapture={mark}>
            <TaskForm
              task={current}
              onDone={() => {
                answered();
                loadGroups();
              }}
              kept={kept}
              slot={slot}
            />
          </div>
        </Card>
      )}
    </Page>
  );
}
