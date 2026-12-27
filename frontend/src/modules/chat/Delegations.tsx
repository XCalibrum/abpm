// SPDX-License-Identifier: LicenseRef-ABPM
// Zlecenia dla sub-agentów w rozmowie: wpis „zlecił robotę agentowi X” i przebieg sub-agenta tylko do odczytu.
import { ChevronDown, ChevronRight, Loader2, Network, TriangleAlert } from "lucide-react";
import { createContext, useContext, useEffect, useMemo, useState } from "react";
import { AgentAvatar } from "@/modules/agents/AgentAvatar";
import type { AvatarColor } from "@/modules/agents/agentsApi";
import { Button, LinkButton } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import { Markdown } from "@/shared/markdown";
import { streamRun, type ArtifactItem, type RunEventItem, type RunStatus } from "./chatApi";
import { Artifacts, ToolList, toolsFrom } from "./runParts";

export interface Delegation {
  id: string;
  parent_run_id: string | null;
  conversation_id: string | null;
  agent_id: string;
  agent_name: string;
  agent_color: AvatarColor;
  status: RunStatus;
  /** kopia tego samego agenta z jego rozmową (`fork_self`) */
  fork?: boolean;
  task: string | null;
  result: string | null;
  error: string | null;
  cost_usd: number | null;
  num_turns: number | null;
}

export interface DelegationDetail {
  run: Delegation;
  /** przodkowie od przebiegu z rozmowy */
  trail: Delegation[];
}

/** Adres bazowy podczatów (`/agents/:id/chat/:rozmowa/sub`). Bez niego zlecenie rozwija się w miejscu. */
export const SubRunBase = createContext<string | null>(null);

const BADGE: Record<RunStatus, string> = {
  queued: "bg-raised text-muted",
  running: "bg-accent/15 text-text",
  succeeded: "bg-success/15 text-success",
  failed: "bg-danger/15 text-danger",
  cancelled: "bg-raised text-muted",
  timeout: "bg-warning/15 text-warning",
};

export function DelegationStatus({ status }: { status: RunStatus }) {
  const t = useT();
  return (
    <span className={cn("inline-flex shrink-0 items-center gap-1 rounded-full px-2 py-0.5 text-xs", BADGE[status])}>
      {status === "running" && <Loader2 size={11} className="animate-spin" aria-hidden />}
      {t(`delegation.status.${status}`)}
    </span>
  );
}

interface Card {
  id: string;
  agent_id: string;
  name: string;
  color: AvatarColor;
  status: RunStatus;
  task: string;
  error: string | null;
  fork: boolean;
  /** przebieg istnieje (można otworzyć) */
  stored: boolean;
}

/** Zlecenia przebiegu: stan z serwera, a gdy przebiegu dziecka już nie ma, to, co zostało w zdarzeniach rodzica. */
function useDelegations(runId: string, events: RunEventItem[]): Card[] {
  const signature = events
    .filter((e) => e.kind === "delegation")
    .map((e) => `${String(e.data.child_run_id)}:${String(e.data.status)}`)
    .join(",");
  const [rows, setRows] = useState<Delegation[]>([]);
  useEffect(() => {
    if (!signature) return;
    let live = true;
    api<{ items: Delegation[] }>(`/runs/${runId}/delegations`).then(
      (r) => live && setRows(r.items),
      () => undefined,
    );
    return () => {
      live = false;
    };
  }, [runId, signature]);
  return useMemo(() => {
    const cards = new Map<string, Card>();
    for (const e of events) {
      if (e.kind !== "delegation") continue;
      const id = String(e.data.child_run_id ?? "");
      cards.set(id, {
        id,
        agent_id: String(e.data.agent_id ?? ""),
        name: String(e.data.agent_name ?? ""),
        color: "blue",
        status: String(e.data.status ?? "running") as RunStatus,
        task: String(e.data.task ?? ""),
        error: typeof e.data.error === "string" ? e.data.error : null,
        fork: e.data.fork === true,
        stored: false,
      });
    }
    if (signature)
      for (const r of rows) {
        // sub-agent omija kolejkę: „queued” w odpowiedzi to tylko chwila między zapisem a startem, już po zdarzeniu
        const status = r.status === "queued" && cards.get(r.id)?.status === "running" ? "running" : r.status;
        cards.set(r.id, { id: r.id, agent_id: r.agent_id, name: r.agent_name, color: r.agent_color, status, task: r.task ?? "", error: r.error, fork: !!r.fork, stored: true });
      }
    return [...cards.values()];
  }, [events, rows, signature]);
}

function DelegationCard({ card, labels }: { card: Card; labels: Record<string, string> }) {
  const t = useT();
  const base = useContext(SubRunBase);
  const [open, setOpen] = useState(false);
  return (
    <li className="space-y-2 rounded-lg border border-border bg-raised/50 p-3">
      <div className="flex flex-wrap items-center gap-2">
        <AgentAvatar id={card.agent_id} name={card.name} color={card.color} size={24} />
        <p className="flex min-w-0 flex-1 items-center gap-1.5 text-sm font-medium">
          <Network size={13} className="shrink-0 text-muted" aria-hidden />
          <span className="min-w-0 break-words">{t(card.fork ? "delegation.forked" : "delegation.sent", { name: card.name })}</span>
        </p>
        <DelegationStatus status={card.status} />
      </div>
      {card.task && <p className="line-clamp-3 whitespace-pre-wrap break-words text-xs text-muted">{card.task}</p>}
      {card.error && card.status !== "succeeded" && <p className="break-words text-xs text-danger">{card.error}</p>}
      {card.stored &&
        (base ? (
          <LinkButton to={`${base}/${card.id}`} aria-label={t("delegation.open_named", { name: card.name })}>
            <ChevronRight size={14} aria-hidden />
            {t("delegation.open")}
          </LinkButton>
        ) : (
          <>
            <Button variant="ghost" aria-expanded={open} aria-label={t("delegation.open_named", { name: card.name })} onClick={() => setOpen((v) => !v)}>
              {open ? <ChevronDown size={14} aria-hidden /> : <ChevronRight size={14} aria-hidden />}
              {t("delegation.open")}
            </Button>
            {open && (
              <div className="border-l-2 border-border pl-3">
                <SubRunTimeline runId={card.id} labels={labels} />
              </div>
            )}
          </>
        ))}
    </li>
  );
}

export function DelegationList({ runId, events, labels }: { runId: string; events: RunEventItem[]; labels: Record<string, string> }) {
  const t = useT();
  const cards = useDelegations(runId, events);
  if (!cards.length) return null;
  return (
    <ul aria-label={t("delegation.list")} className="space-y-2">
      {cards.map((c) => (
        <DelegationCard key={c.id} card={c} labels={labels} />
      ))}
    </ul>
  );
}

type Segment = { kind: "text"; text: string } | { kind: "work"; events: RunEventItem[] };

/**
 * Przebieg w kolejności zdarzeń: teksty i pomiędzy nimi praca (narzędzia, zlecenia). `draft` to tekst płynący na żywo,
 * którego zapisane zdarzenie `text` jeszcze nie przyszło (nie każdy wykonawca je wysyła).
 */
export function segments(events: RunEventItem[], draft: string): Segment[] {
  const out: Segment[] = [];
  for (const e of events) {
    if (e.kind === "text") {
      out.push({ kind: "text", text: String(e.data.text ?? "") });
      continue;
    }
    const last = out[out.length - 1];
    if (last?.kind === "work") last.events.push(e);
    else out.push({ kind: "work", events: [e] });
  }
  if (draft) out.push({ kind: "text", text: draft });
  return out;
}

/** Praca w jednym odcinku: wynik narzędzia może przyjść po tekście, więc stan czytamy ze wszystkich zdarzeń. */
function Work({ runId, events, all, labels }: { runId: string; events: RunEventItem[]; all: RunEventItem[]; labels: Record<string, string> }) {
  const here = new Set(events.filter((e) => e.kind === "tool_use").map((e) => String(e.data.id ?? "")));
  const tools = toolsFrom(all).filter((u) => here.has(u.id));
  // zlecenie pokazuje się raz, tam gdzie się zaczęło, ze wszystkimi późniejszymi zmianami stanu
  const started = new Set(events.filter((e) => e.kind === "delegation" && e.data.status === "running").map((e) => String(e.data.child_run_id)));
  const delegations = all.filter((e) => e.kind === "delegation" && started.has(String(e.data.child_run_id)));
  return (
    <>
      <ToolList tools={tools} labels={labels} />
      <DelegationList runId={runId} events={delegations} labels={labels} />
    </>
  );
}

/** Przebieg sub-agenta: na żywo albo z historii (ten sam strumień), tylko do odczytu. */
export function SubRunTimeline({ runId, labels, onStatus }: { runId: string; labels: Record<string, string>; /** po zmianie stanu przebiegu */ onStatus?: () => void }) {
  const t = useT();
  const [events, setEvents] = useState<RunEventItem[]>([]);
  const [draft, setDraft] = useState("");
  const [detail, setDetail] = useState<DelegationDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [artifacts, setArtifacts] = useState<ArtifactItem[]>([]);
  const [ended, setEnded] = useState(0);

  useEffect(() => {
    let live = true;
    api<DelegationDetail>(`/runs/${runId}/delegation`).then(
      (d) => live && setDetail(d),
      (e: unknown) => live && setError(humanMessage(e)),
    );
    api<{ items: ArtifactItem[] }>(`/runs/${runId}/artifacts`).then(
      (r) => live && setArtifacts(r.items),
      () => undefined,
    );
    return () => {
      live = false;
    };
  }, [runId, ended]);

  useEffect(() => {
    const ctrl = new AbortController();
    setEvents([]);
    setDraft("");
    let pending = "";
    streamRun(
      runId,
      (item) => {
        if (item.kind === "text_delta") {
          pending += String(item.data.text ?? "");
          setDraft(pending);
          return;
        }
        if (item.kind === "text") {
          pending = "";
          setDraft("");
          setEvents((list) => [...list, item]);
        } else if (item.kind === "tool_use" || item.kind === "tool_result" || item.kind === "delegation") {
          // wykonawca bez zdarzeń `text`: tekst przed narzędziem zostaje na swoim miejscu
          const flushed = item.kind === "tool_use" && pending ? pending : "";
          if (flushed) {
            pending = "";
            setDraft("");
          }
          setEvents((list) => [...list, ...(flushed ? [{ kind: "text" as const, data: { text: flushed } }] : []), item]);
        } else if (item.kind === "state" || item.kind === "status") {
          setEnded((n) => n + 1);
          onStatus?.();
        }
      },
      ctrl.signal,
    ).catch(() => undefined);
    return () => ctrl.abort();
  }, [runId, onStatus]);

  const run = detail?.run;
  const finished = !!run && run.status !== "queued" && run.status !== "running";
  const result = (finished && run.result) || "";
  const parts = segments(events, draft);
  // ostatni tekst równy wynikowi nie powtarza się pod nagłówkiem „Wynik”
  const last = parts[parts.length - 1];
  const shown = result && last?.kind === "text" && last.text.trim() === result.trim() ? parts.slice(0, -1) : parts;
  return (
    <div className="space-y-3" aria-live="polite">
      {error && (
        <p role="alert" className="rounded-md border border-danger/50 bg-danger/10 px-3 py-1.5 text-sm text-danger">
          {error}
        </p>
      )}
      {shown.map((part, i) =>
        part.kind === "text" ? <Markdown key={i} text={part.text} /> : <Work key={i} runId={runId} events={part.events} all={events} labels={labels} />,
      )}
      {!finished && !error && !draft && (
        <p className="flex items-center gap-2 text-sm text-muted">
          <Loader2 size={14} className="animate-spin" aria-hidden />
          {run?.status === "queued" ? t("chat.queued") : t("chat.thinking")}
        </p>
      )}
      {result && (
        <section aria-label={t("delegation.result")} className="space-y-1 rounded-lg border border-success/40 bg-success/5 p-3">
          <h3 className="text-xs font-semibold text-muted">{t("delegation.result")}</h3>
          <Markdown text={result} />
        </section>
      )}
      {finished && run.status !== "succeeded" && run.error && (
        <p role="alert" className="flex items-start gap-2 rounded-md border border-warning/50 bg-warning/10 px-3 py-2 text-sm">
          <TriangleAlert size={14} className="mt-0.5 shrink-0 text-warning" aria-hidden />
          <span className="min-w-0 break-words">{run.error}</span>
        </p>
      )}
      <Artifacts items={artifacts} />
    </div>
  );
}
