// SPDX-License-Identifier: LicenseRef-ABPM
import { CheckCircle2, Database, Download, ExternalLink, FileText, Info, Loader2, PanelRightClose, PanelRightOpen, Paperclip, Play, Send, Square, Star, TriangleAlert, Waves, Wrench, X } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { useLocation, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { Button, LinkButton, PageHeader, RelatedList, type RelatedItem } from "@/modules/design_system";
import { AgentAvatar } from "@/modules/agents/AgentAvatar";
import type { AgentDetail } from "@/modules/agents/agentsApi";
import type { CatalogTool } from "@/modules/services/McpPage";
import { ChatSea, readChatSea, saveChatSea } from "@/modules/live";
import { AdvancedOnly, useCurrentUser } from "@/modules/shell";
import { api, humanMessage } from "@/shared/api";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import { useLiveReload } from "@/shared/live";
import { Markdown, type ResultFile } from "@/shared/markdown";
import { ACTIVE, isImage, streamRun, toolLabel, type ArtifactItem, type BuilderItem, type AttachmentItem, type ConversationContext, type ConversationDetail, type ConversationPage, type ConversationSummary, type RunEventItem, type RunItem } from "./chatApi";
import { FavoritesDialog, HISTORY_LIMIT, HistoryPanel } from "./ChatHistory";
import { RecordAttachDialog, RecordChips, type RecordRef } from "@/modules/forms";
import type { ProcessDetail } from "@/modules/process_editor/processApi";
import { needsValues, runPath, startValues } from "@/modules/runs/startForm";
import { conversationFiles, transcript } from "./processStart";

interface ToolUse {
  id: string;
  name: string;
  ok: boolean | null;
}

function toolsFrom(events: RunEventItem[]): ToolUse[] {
  const uses: ToolUse[] = [];
  for (const e of events) {
    if (e.kind === "delegation") {
      const id = `delegation:${String(e.data.child_run_id ?? "")}`;
      const status = String(e.data.status ?? "");
      const known = uses.find((u) => u.id === id);
      if (known) known.ok = status === "succeeded";
      else uses.push({ id, name: `delegate:${String(e.data.agent_name ?? "")}`, ok: status === "running" ? null : status === "succeeded" });
    }
    if (e.kind === "tool_use") uses.push({ id: String(e.data.id ?? ""), name: String(e.data.name ?? ""), ok: null });
    if (e.kind === "tool_result") {
      const use = uses.find((u) => u.id === e.data.tool_use_id);
      if (use) use.ok = !e.data.is_error;
    }
  }
  return uses;
}

function ToolList({ tools, labels }: { tools: ToolUse[]; labels: Record<string, string> }) {
  const t = useT();
  if (!tools.length) return null;
  return (
    <ul aria-label={t("chat.tools_used")} className="space-y-0.5 text-xs text-muted">
      {tools.map((u) => (
        <li key={u.id} className="flex items-center gap-1.5">
          {u.ok === null ? <Loader2 size={12} className="animate-spin" aria-hidden /> : u.ok ? <CheckCircle2 size={12} className="text-success" aria-hidden /> : <TriangleAlert size={12} className="text-warning" aria-hidden />}
          <Wrench size={12} aria-hidden />
          <span>{u.name.startsWith("delegate:") ? t("chat.delegation", { name: u.name.slice(9) }) : toolLabel(u.name, labels, t)}</span>
        </li>
      ))}
    </ul>
  );
}

function Artifacts({ items }: { items: ArtifactItem[] }) {
  const t = useT();
  if (!items.length) return null;
  return (
    <ul aria-label={t("chat.results")} className="flex flex-wrap gap-2">
      {items.map((a) =>
        a.kind === "file" && isImage(a.name) ? (
          <li key={a.id} className="w-full max-w-2xl space-y-1">
            <img src={`/api/artifacts/${a.id}/preview`} alt={a.name} className="max-h-96 rounded-md border border-border bg-white object-contain" />
            <a href={`/api/artifacts/${a.id}/download`} className="inline-flex items-center gap-1.5 text-xs text-muted hover:text-text">
              <Download size={12} aria-hidden />
              {a.name}
            </a>
          </li>
        ) : a.kind === "file" ? (
          <li key={a.id}>
            <a href={`/api/artifacts/${a.id}/download`} className="inline-flex items-center gap-1.5 rounded-md border border-border bg-surface px-2 py-1 text-xs hover:border-accent/60">
              <FileText size={12} aria-hidden />
              {a.name}
              <Download size={12} aria-hidden />
            </a>
          </li>
        ) : (
          <li key={a.id}>
            <a href={a.location} target="_blank" rel="noopener noreferrer" className="inline-flex max-w-xs items-center gap-1.5 truncate rounded-md border border-border bg-surface px-2 py-1 text-xs hover:border-accent/60">
              <ExternalLink size={12} aria-hidden />
              <span className="truncate">{a.name}</span>
            </a>
          </li>
        ),
      )}
    </ul>
  );
}

function AttachmentChips({ items, onRemove }: { items: AttachmentItem[]; onRemove?: (a: AttachmentItem) => void }) {
  const t = useT();
  if (!items.length) return null;
  return (
    <ul className="flex flex-wrap gap-1.5">
      {items.map((a) => (
        <li key={a.id} className="inline-flex items-center gap-1 rounded-full bg-raised px-2 py-0.5 text-xs">
          <Paperclip size={11} aria-hidden />
          {a.name}
          {onRemove && (
            <button type="button" aria-label={t("chat.attachment.remove", { name: a.name })} onClick={() => onRemove(a)} className="text-muted hover:text-text">
              <X size={11} aria-hidden />
            </button>
          )}
        </li>
      ))}
    </ul>
  );
}

/** Zakończona wiadomość agenta: narzędzia, odpowiedź (Markdown), wyniki; szczegóły w widoku zaawansowanym. */
const FILES_HEADER = "\n\nZałączniki (pliki w katalogu roboczym):";
const RECORDS_HEADER = "\n\nRekordy dołączone do rozmowy:";

/** Wiadomość człowieka bez doklejonych list: treść i nazwy dołączonych rekordów. */
export function splitPrompt(prompt: string): { text: string; records: { label: string }[] } {
  const body = prompt.split(FILES_HEADER)[0]!;
  const [text, attached = ""] = body.split(RECORDS_HEADER);
  const records = [...attached.matchAll(/^Rekord obiektu „(.+?)”: (.+) \(id: [^)]+\)$/gm)].map((m) => ({ label: `${m[1]}: ${m[2]}` }));
  return { text: text!, records };
}

export function AgentAnswer({ run, labels }: { run: RunItem; labels: Record<string, string> }) {
  const t = useT();
  const [events, setEvents] = useState<RunEventItem[]>([]);
  const [artifacts, setArtifacts] = useState<ArtifactItem[]>([]);
  useEffect(() => {
    api<RunItem & { events: RunEventItem[] }>(`/runs/${run.id}`).then((r) => setEvents(r.events), () => setEvents([]));
    api<{ items: ArtifactItem[] }>(`/runs/${run.id}/artifacts`).then((r) => setArtifacts(r.items), () => setArtifacts([]));
  }, [run.id]);
  const seconds = run.started_at && run.finished_at ? Math.round((Date.parse(run.finished_at) - Date.parse(run.started_at)) / 1000) : null;
  // pliki, do których agent odwołał się w tekście (`![wykres](wykres.png)`), pokazują się w treści, nie drugi raz pod nią
  const files: ResultFile[] = artifacts.filter((a) => a.kind === "file").map((a) => ({ id: a.id, name: a.name, location: a.location }));
  const text = run.result_text ?? "";
  const inText = new Set(files.filter((f) => text.includes(`](${f.location})`) || text.includes(`](./${f.location})`) || text.includes(`](${f.name})`)).map((f) => f.id));
  return (
    <div className="space-y-2">
      <ToolList tools={toolsFrom(events)} labels={labels} />
      {run.result_text && <Markdown text={run.result_text} files={files} />}
      {run.status !== "succeeded" && run.error && (
        <p role="alert" className="flex items-start gap-2 rounded-md border border-warning/50 bg-warning/10 px-3 py-2 text-sm">
          <TriangleAlert size={14} className="mt-0.5 shrink-0 text-warning" aria-hidden />
          {run.error}
        </p>
      )}
      <Artifacts items={artifacts.filter((a) => !inText.has(a.id))} />
      <AdvancedOnly>
        <p className="text-[11px] text-muted" data-testid="run-meta">
          {[run.model, run.num_turns !== null && t("chat.meta.turns", { n: run.num_turns ?? 0 }), seconds !== null && `${seconds} s`, run.cost_usd !== null && `$${(run.cost_usd ?? 0).toFixed(4)}`, run.runtime_version && `CLI ${run.runtime_version}`].filter(Boolean).join(" · ")}
        </p>
      </AdvancedOnly>
    </div>
  );
}

/** Odpowiedź w toku: tekst na żywo (delty), narzędzia; na końcu wywołuje `onDone`. */
export function LiveAnswer({ run, labels, onDone, onTool }: { run: RunItem; labels: Record<string, string>; onDone: () => void; /** po każdym wyniku narzędzia */ onTool?: () => void }) {
  const t = useT();
  const [text, setText] = useState("");
  const [events, setEvents] = useState<RunEventItem[]>([]);
  useEffect(() => {
    const ctrl = new AbortController();
    let finished = false;
    streamRun(
      run.id,
      (item) => {
        if (item.kind === "text_delta") setText((x) => x + String(item.data.text ?? ""));
        else if (item.kind === "tool_use" || item.kind === "tool_result") {
          setEvents((list) => [...list, item]);
          if (item.kind === "tool_result") onTool?.();
          if (item.kind === "tool_use") setText((x) => (x && !x.endsWith("\n\n") ? `${x}\n\n` : x));
        } else if (item.kind === "status") {
          finished = true;
          onDone();
        }
      },
      ctrl.signal,
    ).then(
      () => {
        if (!finished) onDone();
      },
      () => undefined,
    );
    return () => ctrl.abort();
  }, [run.id, onDone, onTool]);
  return (
    <div className="space-y-2" aria-live="polite">
      <ToolList tools={toolsFrom(events)} labels={labels} />
      {text ? <Markdown text={text} /> : <p className="flex items-center gap-2 text-sm text-muted"><Loader2 size={14} className="animate-spin" aria-hidden />{run.status === "queued" ? t("chat.queued") : t("chat.thinking")}</p>}
    </div>
  );
}

/** Ikona z podsumowaniem agenta: pojawia się po najechaniu albo po ustawieniu na niej fokusu. */
function AgentInfo({ agent }: { agent: AgentDetail }) {
  const t = useT();
  const text = (agent.spec?.description || "").trim();
  const goal = (agent.spec?.goal || "").trim();
  const lines = [
    agent.model && `${t("chat.agent_info.model")}: ${agent.model}`,
    agent.spec?.effort && `${t("agent.effort")}: ${t(`agent.effort.${agent.spec.effort}`)}`,
    t("chat.agent_info.skills", { n: agent.skill_count ?? agent.spec?.skills?.length ?? 0 }),
    t("chat.agent_info.tools", { n: agent.tool_count ?? 0 }),
    agent.memory_mode === "forget" ? t("agent.memory.forget") : t("agent.memory.remember"),
  ].filter(Boolean);
  return (
    <span className="group relative inline-flex">
      <button type="button" aria-label={t("chat.agent_info")} aria-describedby="agent-info" className="inline-flex h-8 w-8 items-center justify-center rounded-md text-muted hover:bg-raised hover:text-text focus-visible:bg-raised">
        <Info size={16} aria-hidden />
      </button>
      <div id="agent-info" role="tooltip" className="pointer-events-none invisible absolute right-0 top-full z-30 mt-1 w-72 space-y-2 rounded-lg border border-border bg-surface p-3 text-left text-sm opacity-0 shadow-lg transition-opacity group-focus-within:visible group-focus-within:opacity-100 group-hover:visible group-hover:opacity-100">
        <div className="flex items-center gap-2">
          <AgentAvatar id={agent.id} name={agent.name} color={agent.avatar.color} size={32} />
          <div className="min-w-0">
            <p className="truncate font-medium">{agent.name}</p>
            {agent.role && <p className="truncate text-xs text-muted">{agent.role}</p>}
          </div>
        </div>
        {text && <p className="whitespace-pre-wrap break-words text-xs">{text}</p>}
        {goal && (
          <p className="whitespace-pre-wrap break-words text-xs">
            <span className="font-medium">{t("chat.agent_info.goal")}: </span>
            {goal.length > 240 ? `${goal.slice(0, 240)}…` : goal}
          </p>
        )}
        <p className="text-xs text-muted">{lines.join(" · ")}</p>
      </div>
    </span>
  );
}

const compact = (n: number): string => (n >= 1000 ? `${(n / 1000).toFixed(n >= 10_000 ? 0 : 1)}k` : String(n));

/** Mała informacja pod polem wpisywania: model i zajętość kontekstu, bez zabierania miejsca rozmowie. */
function ContextLine({ agent, context }: { agent: AgentDetail | null; context: ConversationContext | null | undefined }) {
  const t = useT();
  const model = context?.model || agent?.model;
  if (!model) return null;
  const used = context?.used;
  const window = context?.window;
  const parts = [`${t("chat.agent_info.model")}: ${model}`];
  if (used && window) parts.push(t("chat.context.of", { used: compact(used), window: compact(window), percent: Math.min(100, Math.round((used / window) * 100)) }));
  else if (used) parts.push(t("chat.context.used", { used: compact(used) }));
  else if (window) parts.push(t("chat.context.window", { window: compact(window) }));
  return (
    <p className="px-1 text-[11px] text-muted" data-testid="chat-context">
      {parts.join(" · ")}
    </p>
  );
}

const HISTORY_KEY = "abpm.chat.history";

function readHistoryOpen(): boolean {
  try {
    return localStorage.getItem(HISTORY_KEY) !== "0";
  } catch {
    return true;
  }
}

export function ChatPage() {
  const t = useT();
  const navigate = useNavigate();
  const { agentId = "", conversationId } = useParams();
  const userId = useCurrentUser().user?.id;
  const [seaOn, setSeaOn] = useState(() => readChatSea(userId));
  const toggleSea = () => {
    saveChatSea(!seaOn, userId);
    setSeaOn(!seaOn);
  };
  const [agent, setAgent] = useState<AgentDetail | null>(null);
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [conv, setConv] = useState<ConversationDetail | null>(null);
  const [labels, setLabels] = useState<Record<string, string>>({});
  const [text, setText] = useState("");
  // gotowe pytanie z kroku przewodnika: wpada do pola, a pierwszy [fragment do uzupełnienia] jest zaznaczony
  const guidePrompt = (useLocation().state as { guidePrompt?: string } | null)?.guidePrompt;
  useEffect(() => {
    if (!guidePrompt) return;
    setText(guidePrompt);
    const input = document.getElementById("chat-input") as HTMLTextAreaElement | null;
    const slot = /\[[^\]]+\]/.exec(guidePrompt);
    window.setTimeout(() => {
      input?.focus();
      if (slot) input?.setSelectionRange(slot.index, slot.index + slot[0].length);
    }, 0);
  }, [guidePrompt]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [builderItems, setBuilderItems] = useState<BuilderItem[]>([]);
  const [historyOpen, setHistoryOpen] = useState(readHistoryOpen);
  const toggleHistory = () => {
    const next = !historyOpen;
    setHistoryOpen(next);
    try {
      localStorage.setItem(HISTORY_KEY, next ? "1" : "0");
    } catch {
      /* bez zapisu ustawienie działa do końca sesji */
    }
  };
  const fileRef = useRef<HTMLInputElement>(null);
  const [records, setRecords] = useState<RecordRef[]>([]);
  const [attaching, setAttaching] = useState(false);
  // czat przed startem procesu „Z rozmowy” (`?process=`): tu zbiera się kontekst, rekordy i pliki
  const [params] = useSearchParams();
  const processId = params.get("process");
  const [process, setProcess] = useState<ProcessDetail | null>(null);
  const [starting, setStarting] = useState(false);
  useEffect(() => {
    setProcess(null);
    if (processId) api<ProcessDetail>(`/processes/${processId}`).then(setProcess, (e: unknown) => setError(humanMessage(e)));
  }, [processId]);
  const [favorites, setFavorites] = useState(false);
  const endRef = useRef<HTMLLIElement>(null);
  // załączniki tylko dla agenta, którego skille dają odczyt plików (serwer też tego pilnuje)
  const canRead = conv?.can_read_files ?? agent?.effective_builtin?.some((g) => g.key === "files_read") ?? false;

  useEffect(() => {
    api<AgentDetail>(`/agents/${agentId}`).then(setAgent, (e: unknown) => setError(humanMessage(e)));
    api<{ items: CatalogTool[] }>("/mcp/tools").then(
      (r) => setLabels(Object.fromEntries(r.items.map((x) => [x.name, `${x.service_name} · ${x.title}`]))),
      () => undefined,
    );
  }, [agentId]);

  const loadList = useCallback(() => {
    api<ConversationPage>(`/agents/${agentId}/conversations?limit=${HISTORY_LIMIT}`).then((r) => setConversations(r.items), () => undefined);
  }, [agentId]);
  useEffect(loadList, [loadList]);
  // lista rozmów (w tym tytuł nowej) odświeża się sama, gdy agent zaczyna i kończy pracę
  useLiveReload((e) => e.agent_id === agentId && (e.kind === "run.started" || e.kind === "run.finished"), loadList);

  const loadConv = useCallback(async () => {
    if (!conversationId) {
      setConv(null);
      return;
    }
    try {
      setConv(await api<ConversationDetail>(`/conversations/${conversationId}`));
    } catch (e) {
      setError(humanMessage(e));
    }
  }, [conversationId]);
  useEffect(() => {
    void loadConv();
  }, [loadConv]);

  /** Elementy utworzone w rozmowie przez przewodnika (pusta lista chowa panel). */
  const loadBuilderItems = useCallback(() => {
    if (!conversationId) {
      setBuilderItems([]);
      return;
    }
    api<{ items: BuilderItem[] }>(`/conversations/${conversationId}/builder-items`).then((r) => setBuilderItems(r.items), () => setBuilderItems([]));
  }, [conversationId]);
  useEffect(loadBuilderItems, [loadBuilderItems]);

  useEffect(() => {
    endRef.current?.scrollIntoView?.({ block: "end" });
  }, [conv?.messages.length]);

  const active = conv?.messages.find((m) => ACTIVE.includes(m.status)) ?? null;
  const onDone = useCallback(() => {
    void loadConv();
    loadList();
    loadBuilderItems();
  }, [loadConv, loadList, loadBuilderItems]);
  const relatedItems: RelatedItem[] = builderItems.map((i) => ({ id: i.id, name: i.title || i.id, to: i.link, kind: t(`chat.created.kind.${i.type}`) }));

  /** Rozmowa istnieje albo zostaje założona (pierwsza wiadomość lub pierwszy załącznik). */
  const ensureConversation = async (): Promise<string> => {
    if (conversationId) return conversationId;
    const created = await api<ConversationDetail>(`/agents/${agentId}/conversations`, { method: "POST", body: {} });
    navigate(`/agents/${agentId}/chat/${created.id}${processId ? `?process=${processId}` : ""}`, { replace: true });
    setConv(created);
    return created.id;
  };

  const send = async () => {
    if (busy || (!text.trim() && !conv?.pending_attachments.length && !records.length)) return;
    setBusy(true);
    setError(null);
    try {
      const id = await ensureConversation();
      await api(`/conversations/${id}/messages`, { method: "POST", body: { text, attachment_ids: conv?.pending_attachments.map((a) => a.id) ?? [], ...(records.length ? { records: records.map(({ object_id, record_id }) => ({ object_id, record_id })) } : {}) } });
      setText("");
      setRecords([]);
      setConv(await api<ConversationDetail>(`/conversations/${id}`));
      loadList();
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };

  const startProcess = async () => {
    if (!process) return;
    const typed = text.trim();
    // brakuje wymaganych parametrów: formularz startu, z rozmową i tym, co jeszcze niewysłane
    if (needsValues(process)) return navigate(`/runs/new?process=${process.id}&form=1${conv ? `&conversation=${conv.id}` : ""}`, { state: { records, input: typed } });
    setStarting(true);
    setError(null);
    try {
      const input = [conv ? transcript(conv, t("run.you"), t("run.agent")) : "", typed].filter(Boolean).join("\n\n");
      const files = conv ? await conversationFiles(conv) : [];
      const run = await api<{ id: string }>("/process-runs", { method: "POST", body: { process_id: process.id, source: "chat", values: startValues(process), ...(records.length ? { records: records.map(({ object_id, record_id }) => ({ object_id, record_id })) } : {}), ...(files.length ? { files } : {}), input } });
      navigate(runPath(process, run.id));
    } catch (e) {
      setError(humanMessage(e));
      setStarting(false);
    }
  };

  const attach = async (files: FileList | null) => {
    if (!files?.length) return;
    setError(null);
    try {
      const id = await ensureConversation();
      for (const file of Array.from(files)) {
        const form = new FormData();
        form.append("file", file);
        await api(`/conversations/${id}/attachments`, { method: "POST", body: form });
      }
      setConv(await api<ConversationDetail>(`/conversations/${id}`));
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      if (fileRef.current) fileRef.current.value = "";
    }
  };

  const removeAttachment = async (a: AttachmentItem) => {
    if (!conv) return;
    await api(`/conversations/${conv.id}/attachments/${a.id}`, { method: "DELETE" });
    setConv(await api<ConversationDetail>(`/conversations/${conv.id}`));
  };

  const stop = async () => {
    if (active) await api(`/runs/${active.id}/cancel`, { method: "POST" }).catch(() => undefined);
  };

  const onKey = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      void send();
    }
  };

  const crumbs = useMemo(
    () => [
      { label: t("nav.agents"), to: "/agents" },
      { label: agent?.name ?? "…", to: `/agents/${agentId}` },
    ],
    [agent?.name, agentId, t],
  );

  return (
    <section className="flex h-full min-h-0 flex-col">
      <PageHeader
        title={conv?.title ?? t("chat.title")}
        crumbs={crumbs}
        actions={
          <>
            {agent && <AgentInfo agent={agent} />}
            <Button variant="ghost" aria-label={t("chat.sea")} aria-pressed={seaOn} title={seaOn ? t("chat.sea.hide") : t("chat.sea.show")} onClick={toggleSea}>
              <Waves size={16} aria-hidden className={seaOn ? "text-accent" : "text-muted"} />
            </Button>
            <Button variant="ghost" aria-label={t("chat.favorites")} title={t("chat.favorites")} onClick={() => setFavorites(true)}>
              <Star size={16} aria-hidden />
            </Button>
            {process && (
              <Button variant="primary" busy={starting} disabled={active !== null} onClick={() => void startProcess()}>
                <Play size={14} aria-hidden />
                {t("run.start_named", { name: process.name })}
              </Button>
            )}
            {!processId && conv && conv.messages.length > 0 && (
              <LinkButton to={`/runs/new?conversation=${conv.id}&form=1`}>
                <Play size={14} aria-hidden />
                {t("run.start")}
              </LinkButton>
            )}
            {/* zawsze skrajnie po prawej, nad panelem historii: przycisk nie zmienia miejsca po ukryciu panelu */}
            <Button variant="ghost" aria-label={historyOpen ? t("chat.history.hide") : t("chat.history.show")} aria-expanded={historyOpen} title={historyOpen ? t("chat.history.hide") : t("chat.history.show")} onClick={toggleHistory}>
              {historyOpen ? <PanelRightClose size={16} aria-hidden /> : <PanelRightOpen size={16} aria-hidden />}
            </Button>
          </>
        }
      />
      <div className={cn("grid min-h-0 flex-1 gap-4", historyOpen && "md:grid-cols-[minmax(0,1fr)_15rem]")}>
        <div className="flex min-h-0 flex-col gap-3">
        <RelatedList label={t("chat.created")} items={relatedItems} collapseKey="chat.created" />
        <div className="flex min-h-0 flex-1 flex-col rounded-lg border border-border bg-surface">
          <ol aria-label={t("chat.messages")} className="min-h-0 flex-1 space-y-5 overflow-y-auto overflow-x-hidden p-4">
            {!conv?.messages.length && agent && (
              <li className="flex flex-col items-center gap-2 py-10 text-center">
                <AgentAvatar id={agent.id} name={agent.name} color={agent.avatar.color} size={48} />
                <p className="text-sm text-muted">{agent.role || agent.name}</p>
              </li>
            )}
            {conv?.messages.map((m) => (
              <li key={m.id} className="space-y-3">
                <div className="ml-auto w-fit max-w-[85%] space-y-1.5 rounded-lg bg-accent/10 px-3 py-2">
                  <p className="whitespace-pre-wrap break-words text-sm">{splitPrompt(m.prompt).text}</p>
                  <RecordChips items={splitPrompt(m.prompt).records} />
                  <AttachmentChips items={m.attachments ?? []} />
                </div>
                <div className="flex gap-3">
                  {agent && <AgentAvatar id={agent.id} name={agent.name} color={agent.avatar.color} size={28} />}
                  <div className="min-w-0 flex-1">{ACTIVE.includes(m.status) ? <LiveAnswer run={m} labels={labels} onDone={onDone} /> : <AgentAnswer run={m} labels={labels} />}</div>
                </div>
              </li>
            ))}
            <li ref={endRef} aria-hidden />
          </ol>

          {agent && seaOn && <ChatSea agent={agent} conversationId={conv?.id} />}
          <div className="space-y-2 border-t border-border p-3">
            {error && (
              <p role="alert" className="rounded-md border border-danger/50 bg-danger/10 px-3 py-1.5 text-sm text-danger">
                {error}
              </p>
            )}
            <AttachmentChips items={conv?.pending_attachments ?? []} onRemove={(a) => void removeAttachment(a)} />
            <RecordChips items={records} onRemove={(i) => setRecords((all) => all.filter((_, j) => j !== i))} />
            {attaching && <RecordAttachDialog onClose={() => setAttaching(false)} onPick={(ref) => setRecords((all) => (all.some((x) => x.record_id === ref.record_id) ? all : [...all, ref]))} />}
            <div className="flex items-end gap-2">
              <label htmlFor="chat-input" className="sr-only">
                {t("chat.input")}
              </label>
              <textarea
                id="chat-input"
                rows={2}
                value={text}
                onChange={(e) => setText(e.target.value)}
                onKeyDown={onKey}
                placeholder={t("chat.placeholder")}
                className="min-w-0 flex-1 resize-none whitespace-pre-wrap break-words rounded-md border border-field bg-surface px-3 py-2 text-sm"
              />
              {active ? (
                <Button variant="secondary" onClick={() => void stop()} aria-label={t("chat.stop")}>
                  <Square size={14} aria-hidden />
                  {t("chat.stop")}
                </Button>
              ) : (
                <Button variant="primary" busy={busy} onClick={() => void send()} aria-label={t("chat.send")}>
                  <Send size={14} aria-hidden />
                </Button>
              )}
            </div>
            {/* ikony załączników pod polem wpisywania; informacja o kontekście wyrównana do prawej w tym samym wierszu */}
            <div className="flex items-center gap-1">
              {canRead && (
                <>
                  <input ref={fileRef} type="file" multiple className="sr-only" aria-label={t("chat.attach")} onChange={(e) => void attach(e.target.files)} />
                  <Button variant="ghost" aria-label={t("chat.attach")} title={t("chat.attach")} onClick={() => fileRef.current?.click()} disabled={active !== null}>
                    <Paperclip size={16} aria-hidden />
                  </Button>
                </>
              )}
              <Button variant="ghost" aria-label={t("record.attach")} title={t("record.attach")} onClick={() => setAttaching(true)} disabled={active !== null}>
                <Database size={16} aria-hidden />
              </Button>
              <div className="min-w-0 flex-1 text-right">
                <ContextLine agent={agent} context={conv?.context} />
              </div>
            </div>
          </div>
        </div>
        </div>
        {historyOpen && <HistoryPanel agentId={agentId} items={conversations} currentId={conversationId} onChanged={() => (loadList(), void loadConv())} />}
      </div>
      <FavoritesDialog agentId={agentId} open={favorites} onOpenChange={setFavorites} />
    </section>
  );
}
