// SPDX-License-Identifier: LicenseRef-ABPM
import { ChevronDown, RefreshCw, Square, Swords } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { Button } from "@/modules/design_system";
import { isAlias, type AgentSummary } from "@/modules/agents/agentsApi";
import { lookOf, useOctopusLooks } from "@/modules/agents/octopusLook";
import { api } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { liveClient, useLive, type LiveClient, type LiveMessage, type LiveState, type LiveStatus } from "@/shared/live";
import { createDemoClient, parseDemoOptions } from "./demo";
import { readEffects } from "./liveSettings";
import { SeaScene, type AgentTraits, type SeaStats } from "./SeaScene";

const LOG_MAX = 100;

/** Sztuczna bitwa z przycisku: więcej agentów niż miejsc na pierwszym planie (bitwy w oddali) i więcej statków niż miejsc w puli (kolejka). */
const BATTLE = { demo: "1", agents: "20", ships: "34", slots: "26" };

interface LogLine {
  id: number;
  text: string;
  important: boolean;
}

const DOT: Record<LiveStatus, string> = { live: "bg-success", connecting: "bg-warning", offline: "bg-danger" };

/** Wszyscy agenci, stronami: w Zatoce może pracować dowolny z nich. */
async function allAgents(): Promise<AgentSummary[]> {
  const all: AgentSummary[] = [];
  for (;;) {
    const page = await api<{ items: AgentSummary[]; total?: number }>(`/agents?limit=200&offset=${all.length}`);
    all.push(...page.items);
    if (page.items.length === 0 || all.length >= (page.total ?? all.length)) return all;
  }
}

/** Cechy agentów dla ośmiornic (kolor jest w zdarzeniach, reszta z listy agentów). Brak listy to wygląd domyślny. */
function useTraits(): Record<string, AgentTraits> {
  const [agents, setAgents] = useState<AgentSummary[]>([]);
  const looks = useOctopusLooks();
  useEffect(() => {
    let alive = true;
    allAgents().then(
      (items) => alive && setAgents(items),
      () => undefined,
    );
    return () => {
      alive = false;
    };
  }, []);
  return useMemo(() => {
    const out: Record<string, AgentTraits> = {};
    for (const a of agents) {
      const look = lookOf(looks, a.runtime);
      out[a.id] = { skills: a.skill_count, tools: a.tool_count, knowledge: a.knowledge_count, model: isAlias(a.model) ? a.model : "sonnet", memory: a.memory_mode, accessory: look.accessory, eyes: look.eyes };
    }
    return out;
  }, [agents, looks]);
}

/** Dziennik: kto, co, wynik. Bez treści rozmów. Zdarzenia zbierane w tle i wypisywane co pół sekundy. */
function useJournal(client: LiveClient): { lines: LogLine[]; polite: string } {
  const t = useT();
  const [lines, setLines] = useState<LogLine[]>([]);
  const [polite, setPolite] = useState("");
  const pending = useRef<LogLine[]>([]);
  const counter = useRef(0);
  useEffect(() => {
    // zmiana źródła (prawdziwe dane albo sztuczna bitwa) zaczyna dziennik od zera
    pending.current = [];
    setLines([]);
    setPolite("");
    const push = (text: string, important: boolean) => pending.current.push({ id: (counter.current += 1), text, important });
    const off = client.subscribe((msg: LiveMessage) => {
      if (msg.type !== "event") return;
      const e = msg.event;
      const agent = e.agent_name || e.agent_id;
      if (e.kind === "run.queued") push(t("live.log.queued", { agent }), false);
      else if (e.kind === "run.started") push(t("live.log.started", { agent }), true);
      else if (e.kind === "run.delegated") push(t("live.log.delegated", { agent }), false);
      else if (e.kind === "run.tool_use") push(t("live.log.tool", { agent, tool: e.tool ?? "" }), false);
      else if (e.kind === "run.tool_result") push(t(e.ok === false ? "live.log.tool_error" : "live.log.tool_ok", { agent }), e.ok === false);
      else if (e.kind === "run.finished") push(t("live.log.finished", { agent, status: t(`live.status.${e.status ?? "succeeded"}`) }), true);
    });
    const timer = setInterval(() => {
      if (!pending.current.length) return;
      const batch = pending.current;
      pending.current = [];
      setLines((old) => [...batch.slice().reverse(), ...old].slice(0, LOG_MAX));
      const last = batch.filter((l) => l.important).pop();
      if (last) setPolite(last.text);
    }, 500);
    return () => {
      off();
      clearInterval(timer);
    };
  }, [client, t]);
  return { lines, polite };
}

function Slots({ used, limit }: { used: number; limit: number }) {
  const t = useT();
  const shown = Math.min(limit, 24);
  return (
    <span className="flex items-center gap-2" aria-label={t("live.slots_used", { used, limit })}>
      <span aria-hidden className="flex gap-0.5">
        {Array.from({ length: shown }, (_, i) => (
          <span key={i} className={`h-3 w-2 rounded-sm ${i < used ? "bg-accent" : "border border-border bg-raised"}`} />
        ))}
      </span>
      <span>{t("live.slots_used", { used, limit })}</span>
    </span>
  );
}

/** Przyczyna braku połączenia po ludzku: brak sesji, serwer nieosiągalny albo odmowa z kodem. */
function reason(t: ReturnType<typeof useT>, error: string | null): string | null {
  if (!error) return null;
  if (error === "auth.required") return t("live.conn.why.auth");
  if (error === "network") return t("live.conn.why.network");
  if (/^http 50[234]$/.test(error)) return t("live.conn.why.restart");
  return t("live.conn.why.http", { code: error.replace(/^http /, "") });
}

/** Stan połączenia ze strumieniem: kropka, napis, przyczyna i numer próby, przycisk ponowienia przy braku połączenia. */
function ConnectionBadge({ state, client, demo }: { state: LiveState; client: LiveClient; demo: boolean }) {
  const t = useT();
  const why = state.status === "offline" ? reason(t, state.error) : null;
  return (
    <span className="flex flex-wrap items-center gap-2" data-testid="live-connection">
      <span aria-hidden className={`h-2.5 w-2.5 rounded-full ${DOT[state.status]}`} />
      {!demo && t(`live.conn.${state.status}`)}
      {why && <span className="text-muted">{why}</span>}
      {state.status !== "live" && state.attempt > 0 && state.error !== "auth.required" && <span className="text-muted">{t("live.conn.attempt", { n: state.attempt })}</span>}
      {state.status === "offline" && (
        <Button variant="ghost" className="h-7 px-2 text-xs" onClick={() => client.reconnect()}>
          <RefreshCw size={12} aria-hidden />
          {t("live.conn.retry")}
        </Button>
      )}
      {demo && <span className="rounded bg-raised px-1.5 text-xs text-muted">{t("live.demo")}</span>}
    </span>
  );
}

/**
 * Zatoka: żywa mapa pracy agentów. Ośmiornica to agent, statek to uruchomienie, armaty to narzędzia, łucznicy to wypowiedzi.
 * Treść bez ramy ekranu: pokazuje ją Dziennik na żywo jako widok „Zatoka” (`/log?view=sea`).
 */
export function LiveBoard() {
  const t = useT();
  const nav = useNavigate();
  const { search } = useLocation();
  const demo = new URLSearchParams(search).get("demo") === "1";
  const client = useMemo(() => (demo ? createDemoClient(parseDemoOptions(search)) : liveClient), [demo, search]);
  const state = useLive(client);
  const traits = useTraits();
  const { lines, polite } = useJournal(client);
  const [stats, setStats] = useState<SeaStats | null>(null);
  const [effects] = useState(readEffects);
  const [, setParams] = useSearchParams();
  const toggleDemo = () =>
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        for (const [key, value] of Object.entries(BATTLE)) {
          if (demo) next.delete(key);
          else next.set(key, value);
        }
        return next;
      },
      { replace: true },
    );
  const runs = Object.values(state.runs);
  const running = runs.filter((r) => r.status === "running").length;
  const hour = state.lastHour;

  return (
    <>
      <SeaScene
        key={demo ? "demo" : "live"}
        client={client}
        traits={traits}
        effects={demo || effects}
        onSelect={demo ? undefined : (s) => nav(`/live/${s.kind}/${s.id}`)}
        onStats={setStats}
        className="h-[calc(100vh-16rem)] min-h-[22rem]"
      />
      <p className="sr-only" role="status" aria-live="polite">
        {polite}
      </p>
      <div className="flex flex-wrap items-center gap-x-5 gap-y-1 rounded-lg border border-border bg-surface px-4 py-2 text-sm" data-testid="live-counters">
        <ConnectionBadge state={state} client={client} demo={demo} />
        <Slots used={state.slots.used} limit={state.slots.limit} />
        <span>{t("live.queued", { n: state.queued })}</span>
        <span className="text-muted">
          {t("live.hour", { runs: hour.runs, failed: hour.failed })}
          {hour.avg_ms !== null && `, ${t("live.hour_avg", { s: Math.round(hour.avg_ms / 100) / 10 })}`}
          {hour.cost_usd > 0 && `, ${t("live.hour_cost", { cost: hour.cost_usd.toFixed(2) })}`}
        </span>
        <span className="sr-only">{t("live.scene_label", { running, queued: state.queued })}</span>
        <Button variant="ghost" className="ml-auto h-7 px-2 text-xs" onClick={toggleDemo}>
          {demo ? <Square size={12} aria-hidden /> : <Swords size={12} aria-hidden />}
          {t(demo ? "live.battle_stop" : "live.battle_start")}
        </Button>
      </div>
      <details className="group rounded-lg border border-border bg-surface">
        <summary className="flex cursor-pointer list-none items-center justify-between px-4 py-2 text-sm font-medium">
          {t("live.log")}
          <ChevronDown size={16} aria-hidden className="transition-transform group-open:rotate-180" />
        </summary>
        <div className="grid gap-4 border-t border-border px-4 py-3 text-sm md:grid-cols-2">
          <ul aria-label={t("live.log")} className="max-h-72 space-y-0.5 overflow-y-auto overflow-x-hidden" data-testid="live-log">
            {lines.length === 0 ? <li className="text-muted">{t("live.log_empty")}</li> : lines.map((l) => <li key={l.id}>{l.text}</li>)}
          </ul>
          <div>
            <h2 className="mb-1 text-xs font-semibold uppercase text-muted">{t("live.away_list")}</h2>
            <ul data-testid="live-away" className="max-h-72 space-y-0.5 overflow-y-auto overflow-x-hidden">
              {stats && stats.horizon.length > 0 ? stats.horizon.map((h) => <li key={h.agentId}>{t("live.away_row", { name: h.name, ships: h.ships, queued: h.queued })}</li>) : <li className="text-muted">{t("live.away_empty")}</li>}
            </ul>
          </div>
        </div>
      </details>
    </>
  );
}
