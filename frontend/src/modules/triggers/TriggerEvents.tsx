// SPDX-License-Identifier: LicenseRef-ABPM
import { AlertTriangle, Ban, CheckCircle2, ChevronDown, ChevronRight, Hourglass, ListOrdered, RotateCcw, SearchX, ShieldCheck, Wrench } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Alert, Button, EmptyState, Page, PAGE_SIZES, Pagination, Segmented, usePageSize } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { pageParams, useAssistantList } from "@/shared/assistantList";
import { useT } from "@/shared/i18n";
import { useFilterState } from "@/shared/filterState";

const BASE = "/config/triggers";

export type TriggerEventStatus = "pending" | "done" | "failed" | "unmatched" | "rejected" | "repair" | "verified";
export interface TriggerEvent {
  id: string;
  status: TriggerEventStatus;
  attempts: number;
  error: string | null;
  /** skąd wiadomość: `temat:partycja:offset`, `amqp:id` albo klucz idempotencji webhooka */
  source?: string | null;
  /** jak dotarło: metoda HTTP (GET, POST), SOAP, KAFKA, AMQP, SCHEDULE albo TEST; brak u starych wpisów */
  method?: string | null;
  runs: string[];
  started?: { process_id: string; process: string; run_id: string }[];
  payload: Record<string, unknown>;
  received_at: string;
  processed_at?: string | null;
}
/** Ostatnie 24 h usługi: zdarzenia wg statusu i czas ostatniego odebranego. */
export interface EventStats {
  counts: Partial<Record<TriggerEventStatus, number>>;
  last_at: string | null;
}

export const STATUS_LOOK: Record<TriggerEventStatus, { icon: typeof Hourglass; tone: string }> = {
  pending: { icon: Hourglass, tone: "text-warning" },
  done: { icon: CheckCircle2, tone: "text-success" },
  failed: { icon: AlertTriangle, tone: "text-danger" },
  unmatched: { icon: SearchX, tone: "text-warning" },
  rejected: { icon: Ban, tone: "text-danger" },
  repair: { icon: Wrench, tone: "text-warning" },
  verified: { icon: ShieldCheck, tone: "text-success" },
};
const REPLAYABLE: TriggerEventStatus[] = ["failed", "unmatched"];

export const formatTime = (iso: string) => new Date(iso).toLocaleString("pl-PL", { dateStyle: "short", timeStyle: "medium" });

type Filter = "all" | "done" | "failed" | "unmatched" | "rejected" | "repair" | "pending" | "verified";
const FILTER_STATUS: Record<Filter, string> = { all: "", done: "done", failed: "failed", unmatched: "unmatched", rejected: "rejected", repair: "repair", pending: "pending", verified: "verified" };
const FILTERS: Filter[] = ["all", "done", "failed", "unmatched", "rejected", "repair", "pending", "verified"];
/** Dziennik odświeża się sam: konsument zapisuje zdarzenia na innym węźle, więc to odpytywanie, nie strumień. */
export const EVENTS_REFRESH_MS = 3000;

/** Liczniki z 24 h i czas ostatniej wiadomości (karta i formularz usługi). Liczniki zawsze zaczynają się od nowej
 *  linii pod „Ostatnia wiadomość/Ostatnie uruchomienie”, niezależnie od szerokości kafelka. */
export function EventStatsLine({ stats, className, schedule = false }: { stats?: EventStats | null; className?: string; schedule?: boolean }) {
  const t = useT();
  if (!stats) return null;
  const parts = (["done", "failed", "unmatched", "rejected", "pending", "verified"] as TriggerEventStatus[]).filter((s) => stats.counts[s]);
  return (
    <span className={`inline-flex flex-col items-start gap-y-0.5 ${className ?? ""}`}>
      <span>{stats.last_at ? t(schedule ? "trigger.schedule.events_last" : "trigger.events.last", { time: formatTime(stats.last_at) }) : t(schedule ? "trigger.schedule.never" : "trigger.events.never")}</span>
      {parts.length > 0 && (
        <span className="inline-flex flex-wrap items-center gap-x-2">
          {parts.map((s) => {
            const { icon: Icon, tone } = STATUS_LOOK[s];
            return (
              <span key={s} className={`inline-flex items-center gap-1 ${tone}`} title={t("trigger.events.day")}>
                <Icon size={12} aria-hidden />
                {`${t(`trigger.status.${s}`)}: ${stats.counts[s]}`}
              </span>
            );
          })}
        </span>
      )}
    </span>
  );
}

/** Panel w formularzu usługi: ostatnia wiadomość i liczniki z 24 h (odświeżane), z przejściem do dziennika. */
export function EventsPanel({ serviceId, schedule = false }: { serviceId: string; schedule?: boolean }) {
  const t = useT();
  const [stats, setStats] = useState<EventStats | null>(null);
  useEffect(() => {
    const load = () => api<{ events?: EventStats | null }>(`/trigger-services/${serviceId}`).then((s) => setStats(s.events ?? null), () => undefined);
    void load();
    const timer = setInterval(() => void load(), EVENTS_REFRESH_MS * 2);
    return () => clearInterval(timer);
  }, [serviceId]);
  if (!stats) return null;
  return (
    <Link to={`${BASE}/${serviceId}/events`} className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-lg border border-border px-3 py-2 text-sm hover:bg-raised">
      <ListOrdered size={14} aria-hidden className="text-muted" />
      <EventStatsLine stats={stats} schedule={schedule} className="text-xs text-muted" />
      <span className="ml-auto text-xs link">{t(schedule ? "trigger.schedule.log" : "trigger.events.open")}</span>
    </Link>
  );
}

/** Pochodzenie uruchomienia harmonogramu: termin z cronu (`schedule:<termin>`) albo „Uruchom teraz” (`now:…`). */
function scheduleSource(source: string, t: ReturnType<typeof useT>): string {
  if (source.startsWith("now:")) return t("trigger.schedule.source_now");
  if (source.startsWith("schedule:")) return t("trigger.schedule.source_planned", { time: formatTime(source.slice("schedule:".length)) });
  return source;
}

function EventRow({ e, serviceId, onReplayed, schedule = false }: { e: TriggerEvent; serviceId: string; onReplayed: () => void; schedule?: boolean }) {
  const t = useT();
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const { icon: Icon, tone } = STATUS_LOOK[e.status] ?? STATUS_LOOK.pending;
  const started = e.started ?? e.runs.map((run_id) => ({ process_id: "", process: "", run_id }));
  const replay = async () => {
    setBusy(true);
    setError(null);
    try {
      await api(`/trigger-services/${serviceId}/events/${e.id}/replay`, { method: "POST" });
      onReplayed();
    } catch (err) {
      setError(humanMessage(err));
    } finally {
      setBusy(false);
    }
  };
  return (
    <li className="space-y-1 px-3 py-2 text-sm">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <span className={`inline-flex items-center gap-1.5 font-medium ${tone}`}>
          <Icon size={14} aria-hidden />
          {t(`trigger.status.${e.status}`)}
        </span>
        <span className="text-xs text-muted">{formatTime(e.received_at)}</span>
        {e.method && <span className="rounded border border-border px-1.5 text-xs font-medium text-muted" title={t("trigger.events.method")}>{e.method}</span>}
        {e.source && <span className="truncate text-xs text-muted" title={t("trigger.events.source")}>{schedule ? scheduleSource(e.source, t) : e.source}</span>}
        {e.attempts > 1 && <span className="text-xs text-muted">{t("trigger.attempts", { count: e.attempts })}</span>}
        {started.map((r) => (
          <Link key={r.run_id} to={`/runs/${r.run_id}`} className="text-xs link">
            {r.process ? t("trigger.events.run_of", { name: r.process }) : t("trigger.run")}
          </Link>
        ))}
        {REPLAYABLE.includes(e.status) && (
          <Button variant="ghost" className="ml-auto px-2 py-0.5 text-xs" busy={busy} onClick={() => void replay()}>
            <RotateCcw size={12} aria-hidden />
            {t("trigger.events.replay")}
          </Button>
        )}
      </div>
      {e.error && <p className={`text-xs ${e.status === "unmatched" || e.status === "repair" ? "text-warning" : "text-danger"}`}>{e.error}</p>}
      {error && <p className="text-xs text-danger">{error}</p>}
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className="flex max-w-full items-center gap-1 text-left text-xs text-muted hover:text-text">
        {open ? <ChevronDown size={12} aria-hidden /> : <ChevronRight size={12} aria-hidden />}
        <span className={open ? "" : "truncate"}>{open ? t("trigger.events.payload") : JSON.stringify(e.payload)}</span>
      </button>
      {open && <pre className="max-h-80 overflow-y-auto overflow-x-hidden whitespace-pre-wrap break-words rounded-md bg-raised p-2 text-xs">{JSON.stringify(e.payload, null, 2)}</pre>}
    </li>
  );
}

/** Dziennik zdarzeń usługi (`/config/triggers/:id/events`): każda odebrana wiadomość z wynikiem (przebieg, błąd, brak
 *  odbiorcy, odrzucenie), odświeżany na bieżąco. Nieudane i bez odbiorcy da się przetworzyć ponownie. */
export function TriggerEventsPage() {
  const t = useT();
  const { serviceId = "" } = useParams();
  const [filter, setFilter] = useFilterState<Filter>("status", "all");
  const [items, setItems] = useState<TriggerEvent[] | null>(null);
  const [total, setTotal] = useState(0);
  const [name, setName] = useState("");
  const [schedule, setSchedule] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [size, setSize] = usePageSize("rows");
  const [offset, setOffset] = useState(0);

  const fetchPage = useCallback(
    (limit: number, offset: number) => {
      const params = new URLSearchParams({ limit: String(limit), offset: String(offset) });
      if (FILTER_STATUS[filter]) params.set("status", FILTER_STATUS[filter]);
      return api<{ items: TriggerEvent[]; total: number }>(`/trigger-services/${serviceId}/events?${params}`);
    },
    [serviceId, filter],
  );
  const refresh = useCallback(
    () =>
      fetchPage(size, offset).then(
        (r) => (setItems(r.items), setTotal(r.total), setError(null)),
        (e: unknown) => setError(humanMessage(e)),
      ),
    [fetchPage, size, offset],
  );
  useEffect(() => {
    setItems(null);
    void refresh();
    const timer = setInterval(() => void refresh(), EVENTS_REFRESH_MS);
    return () => clearInterval(timer);
  }, [refresh]);
  useEffect(() => {
    api<{ name: string; kind: string }>(`/trigger-services/${serviceId}`).then(
      (s) => {
        setName(s.name);
        setSchedule(s.kind === "schedule");
      },
      () => undefined,
    );
  }, [serviceId]);

  // treść zdarzeń zostaje na ekranie: czat dostaje same filtry i liczbę
  useAssistantList({
    params: [
      { key: "status", label: t("trigger.events.filter"), value: filter, set: (f: Filter) => (setFilter(f), setOffset(0)), options: FILTERS.map((f) => ({ value: f, label: t(`trigger.events.filter.${f}`) })) },
      ...pageParams(t, Math.floor(offset / size) + 1, (p) => setOffset((p - 1) * size), size, (n) => (setSize(n), setOffset(0)), PAGE_SIZES.rows),
    ],
    total,
    ready: items !== null,
  });

  const shown = items?.length ?? 0;
  const replayAll = async () => {
    setBusy(true);
    setNotice(null);
    try {
      const r = await api<{ count: number }>(`/trigger-services/${serviceId}/events/replay`, { method: "POST" });
      setNotice(t("trigger.events.replayed", { count: r.count }));
      void refresh();
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };
  const hasReplayable = items?.some((e) => REPLAYABLE.includes(e.status)) ?? false;

  return (
    <Page title={t(schedule ? "trigger.schedule.log" : "trigger.events")} crumbs={[{ label: t("nav.triggers"), to: BASE }, { label: name || t("trigger.back"), to: `${BASE}/${serviceId}` }]}>
      {error && <Alert>{error}</Alert>}
      {notice && <p role="status" className="text-sm text-success">{notice}</p>}
      <div className="flex flex-wrap items-center gap-3">
        <Segmented label={t("trigger.events.filter")} value={filter} onChange={(f) => (setFilter(f), setOffset(0))} options={FILTERS.map((f) => ({ value: f, label: t(`trigger.events.filter.${f}`) }))} />
        {items && <span className="text-xs text-muted">{t("run.count", { shown, total })}</span>}
        {hasReplayable && (
          <Button variant="ghost" className="ml-auto" busy={busy} onClick={() => void replayAll()}>
            <RotateCcw size={14} aria-hidden />
            {t("trigger.events.replay_all")}
          </Button>
        )}
      </div>
      {items && items.length === 0 && <EmptyState icon={ListOrdered} text={t(filter === "all" ? "trigger.no_events" : "trigger.events.none_filtered")} />}
      {items && items.length > 0 && (
        <ul aria-label={t("trigger.events")} className="divide-y divide-border overflow-hidden rounded-lg border border-border bg-surface">
          {items.map((e) => (
            <EventRow key={e.id} e={e} serviceId={serviceId} schedule={schedule} onReplayed={() => void refresh()} />
          ))}
        </ul>
      )}
      {items && <Pagination top kind="rows" page={Math.floor(offset / size) + 1} size={size} total={total} onPage={(p) => setOffset((p - 1) * size)} onSize={(n) => (setSize(n), setOffset(0))} />}
    </Page>
  );
}
