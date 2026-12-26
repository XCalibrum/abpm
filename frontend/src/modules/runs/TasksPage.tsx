// SPDX-License-Identifier: LicenseRef-ABPM
import { ClipboardCheck, ExternalLink, Route } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Alert, Button, Card, EmptyState, FilterBar, Page } from "@/modules/design_system";
import { useAccess } from "@/modules/shell";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { useElementLive } from "@/shared/live";
import { TasksTabs } from "./ResultsPages";
import type { Kept } from "./keep";
import { repairMeta } from "./RepairTask";
import { FOLLOW_POLL_MS, FollowBar, RunWaiting } from "./RunFollow";
import { formatTime } from "./runsFormat";
import { TaskForm } from "./TaskForm";
import { TaskGroupsCard, useTaskGroups } from "./TaskGroups";
import { TasksQueue } from "./TasksQueue";
import type { HumanTask } from "./runsApi";
import { savedLocally } from "@/shared/saveStatus";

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
type Order = "oldest" | "newest";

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
  const [items, setItems] = useState<HumanTask[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [unread, setUnread] = useState(0);
  const [groups, loadGroups] = useTaskGroups();
  const [order, setOrder] = useState<Order>(() => (localStorage.getItem(ORDER_KEY) === "newest" ? "newest" : "oldest"));
  const [query, setQuery] = useState("");
  const [process, setProcess] = useState<string | null>(null);
  const [kept] = useState<Kept>(() => new Map());
  const [params, setParams] = useSearchParams();
  const selected = params.get("task");
  // tryb procesu: widać tylko zadania jednego przebiegu, a między nimi ośmiornica czeka na kolejne
  const followRun = params.get("run");
  const load = useCallback(
    () => {
      void api<{ unread: number }>("/results?limit=1").then((r) => setUnread(r.unread), () => undefined);
      return api<{ items: HumanTask[] }>(`/tasks?order=${order}`).then(
        (r) => setItems(r.items),
        (e: unknown) => setError(humanMessage(e)),
      );
    },
    [order],
  );
  useEffect(() => {
    void load();
    const timer = setInterval(() => void load(), followRun ? FOLLOW_POLL_MS : 5000);
    return () => clearInterval(timer);
  }, [load, followRun]);
  // ktoś przyjął, zamknął albo dodał zadanie: lista odświeża się od razu, bez czekania na kolejne pytanie
  useElementLive("task", null, () => void load());
  /** zadania, w których coś wpisano: zamknięte przez kogoś innego zostają na ekranie */
  const typed = useRef(new Set<string>());
  const held = useRef<HumanTask | null>(null);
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

  const needle = query.trim().toLocaleLowerCase("pl");
  const filtered = (items ?? []).filter((i) =>
    followRun ? i.run_id === followRun : (process === null || (i.process_name ?? "") === process) && (!needle || `${i.title} ${i.process_name ?? ""}`.toLocaleLowerCase("pl").includes(needle)),
  );
  // nazwa śledzonego procesu: z jego zadań (zapamiętana, gdy chwilowo żadnego nie ma)
  const [followName, setFollowName] = useState("");
  const runName = filtered[0]?.process_name ?? "";
  if (followRun && runName && runName !== followName) setFollowName(runName);
  // po wysłaniu odpowiedzi zadanie znika, a na jego miejsce wchodzi następne z tej samej pozycji
  const [lastAt, setLastAt] = useState(0);
  const at = filtered.findIndex((i) => i.id === selected);
  if (at >= 0 && at !== lastAt) setLastAt(at);
  const gone = !!selected && !!items && held.current?.id === selected && typed.current.has(selected) && !items.some((i) => i.id === selected);
  const current = gone ? held.current! : filtered[at >= 0 ? at : Math.min(lastAt, filtered.length - 1)];
  held.current = current ?? null;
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
  const sameRun = current ? (items ?? []).filter((i) => i.run_id === current.run_id && i.id !== current.id) : [];
  const filter = (change: () => void) => {
    change();
    setLastAt(0);
  };

  if (followRun) {
    const others = (items ?? []).filter((i) => i.run_id !== followRun).length;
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
      {(groups.length > 0 || !(items && items.length > 1 && current)) && <TasksTabs current="open" unread={unread} />}
      {error && <Alert>{error}</Alert>}
      <TaskGroupsCard groups={groups} />
      {items && items.length === 0 && !current && <EmptyState icon={ClipboardCheck} text={t("empty.tasks")} />}
      {items && items.length > 1 && current && !gone && (
        <TasksQueue lead={groups.length > 0 ? undefined : <TasksTabs current="open" unread={unread} />} query={query} onQuery={(v) => filter(() => setQuery(v))} order={order} onOrder={(v) => { localStorage.setItem(ORDER_KEY, v); savedLocally(); filter(() => setOrder(v)); }} items={filtered} current={current} onSelect={select} processes={countByProcess(items)} process={process} onProcess={(p) => filter(() => setProcess(p))} />
      )}
      {items && items.length > 1 && !current && (
        <FilterBar search={query} onSearch={(v) => filter(() => setQuery(v))} searchLabel={t("tasks.queue.search")} label={t("filters.title")} active={[]} />
      )}
      {items && items.length > 0 && !current && <EmptyState icon={ClipboardCheck} text={t("tasks.queue.no_match")} />}
      {current && (
        <Card
          key={current.id}
          title={current.title}
          actions={
            <>
              <span ref={setSlot} className="contents" />
              {current.run_id && (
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
            {sameRun.length > 0 && (
              <button
                type="button"
                className="text-xs link"
                onClick={() => {
                  setQuery("");
                  setProcess(null);
                  select(sameRun[0]!.id);
                }}
              >
                {t("tasks.queue.same_run", { count: sameRun.length })}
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
