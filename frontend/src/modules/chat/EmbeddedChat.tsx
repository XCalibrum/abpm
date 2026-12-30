// SPDX-License-Identifier: LicenseRef-ABPM
import { History, Plus, Send, Square } from "lucide-react";
import { useCallback, useEffect, useId, useRef, useState } from "react";
import { AgentAvatar } from "@/modules/agents/AgentAvatar";
import type { AvatarColor } from "@/modules/agents/agentsApi";
import { Button } from "@/modules/design_system";
import { humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { Markdown } from "@/shared/markdown";
import { AgentAnswer, LiveAnswer, splitPrompt } from "./ChatPage";
import { ACTIVE, type ConversationDetail, type ConversationSummary } from "./chatApi";

export interface EmbeddedAgent {
  id: string;
  name: string;
  color?: AvatarColor | null;
}

/** Skąd osadzony czat bierze rozmowy (np. komponent strony: dostęp dzięki udostępnieniu strony). */
export interface ChatEndpoints {
  overview: () => Promise<{ agent: EmbeddedAgent; greeting: string; conversations: ConversationSummary[] }>;
  start: () => Promise<ConversationDetail>;
  load: (id: string) => Promise<ConversationDetail>;
  send: (id: string, text: string) => Promise<unknown>;
  stop: (id: string) => Promise<unknown>;
}

/**
 * Czat z agentem osadzony w treści (np. na stronie): powitanie, wiadomości z odpowiedzią na żywo, wcześniejsze rozmowy
 * oglądającego. Rozmowa powstaje dopiero przy pierwszej wiadomości, więc samo otwarcie strony nie zostawia pustych.
 */
export function EmbeddedChat({ endpoints, height, showHistory, label }: { endpoints: ChatEndpoints; height: number; showHistory: boolean; label: string }) {
  const t = useT();
  const inputId = useId();
  const [agent, setAgent] = useState<EmbeddedAgent | null>(null);
  const [greeting, setGreeting] = useState("");
  const [history, setHistory] = useState<ConversationSummary[]>([]);
  const [showList, setShowList] = useState(false);
  const [conv, setConv] = useState<ConversationDetail | null>(null);
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const end = useRef<HTMLLIElement>(null);
  const api = useRef(endpoints);
  api.current = endpoints;

  const refresh = useCallback(async () => {
    try {
      const o = await api.current.overview();
      setAgent(o.agent);
      setGreeting(o.greeting);
      setHistory(o.conversations);
    } catch (e) {
      setError(humanMessage(e));
    }
  }, []);
  useEffect(() => void refresh(), [refresh]);
  useEffect(() => {
    end.current?.scrollIntoView?.({ block: "end" });
  }, [conv?.messages.length]);

  const reload = useCallback(async () => {
    if (!conv?.id) return;
    try {
      setConv(await api.current.load(conv.id));
    } catch (e) {
      setError(humanMessage(e));
    }
  }, [conv?.id]);
  const onDone = useCallback(() => {
    void reload();
    if (showHistory) void refresh();
  }, [reload, refresh, showHistory]);

  const active = conv?.messages.find((m) => ACTIVE.includes(m.status)) ?? null;
  const send = async () => {
    const message = text.trim();
    if (busy || active || !message) return;
    setBusy(true);
    setError(null);
    try {
      const current = conv ?? (await api.current.start());
      await api.current.send(current.id, message);
      setText("");
      setConv(await api.current.load(current.id));
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };
  const open = async (id: string) => {
    setShowList(false);
    setError(null);
    try {
      setConv(await api.current.load(id));
    } catch (e) {
      setError(humanMessage(e));
    }
  };

  return (
    <div className="flex flex-col gap-2" style={{ height }}>
      <div className="flex items-center gap-2">
        {agent && <AgentAvatar id={agent.id} name={agent.name} color={agent.color ?? "blue"} size={28} />}
        <span className="min-w-0 flex-1 truncate text-sm font-semibold">{agent?.name ?? "…"}</span>
        {showHistory && history.length > 0 && (
          <Button variant="ghost" aria-label={t("pages.chat.history")} aria-expanded={showList} title={t("pages.chat.history")} onClick={() => setShowList((v) => !v)}>
            <History size={14} aria-hidden />
          </Button>
        )}
        {conv && (
          <Button variant="ghost" aria-label={t("pages.chat.new")} title={t("pages.chat.new")} onClick={() => setConv(null)}>
            <Plus size={14} aria-hidden />
          </Button>
        )}
      </div>
      {showList && (
        <ul aria-label={t("pages.chat.history")} className="max-h-40 divide-y divide-border overflow-y-auto overflow-x-hidden rounded-md border border-border">
          {history.map((h) => (
            <li key={h.id}>
              <button type="button" onClick={() => void open(h.id)} className="flex w-full items-baseline gap-2 px-3 py-1.5 text-left text-sm hover:bg-raised">
                <span className="min-w-0 flex-1 truncate">{h.title}</span>
                <span className="shrink-0 text-xs text-muted">{new Date(h.updated_at).toLocaleDateString()}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      <ol aria-label={label} className="min-h-0 flex-1 space-y-3 overflow-y-auto overflow-x-hidden rounded-md border border-border p-3">
        {greeting && (
          <li className="w-fit max-w-[90%] rounded-lg bg-raised px-3 py-2 text-sm">
            <Markdown text={greeting} />
          </li>
        )}
        {conv?.messages.map((m) => (
          <li key={m.id} className="space-y-2">
            <div className="ml-auto w-fit max-w-[90%] rounded-lg bg-accent/10 px-3 py-2">
              <p className="whitespace-pre-wrap break-words text-sm">{splitPrompt(m.prompt).text}</p>
            </div>
            <div className="min-w-0 break-words">{ACTIVE.includes(m.status) ? <LiveAnswer run={m} labels={{}} onDone={onDone} /> : <AgentAnswer run={m} labels={{}} />}</div>
          </li>
        ))}
        <li ref={end} aria-hidden />
      </ol>
      {error && (
        <p role="alert" className="rounded-md border border-danger/50 bg-danger/10 px-3 py-1.5 text-sm text-danger">
          {error}
        </p>
      )}
      <div className="flex">
        <label htmlFor={inputId} className="sr-only">
          {t("chat.input")}
        </label>
        <textarea
          id={inputId}
          rows={2}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              void send();
            }
          }}
          placeholder={t("pages.chat.placeholder")}
          className="min-w-0 flex-1 resize-none rounded-md border border-field bg-surface px-3 py-2 text-sm"
        />
      </div>
      <div className="flex justify-end">
        {active && conv ? (
          <Button aria-label={t("chat.stop")} onClick={() => void api.current.stop(conv.id).catch(() => undefined)}>
            <Square size={14} aria-hidden />
          </Button>
        ) : (
          <Button variant="primary" busy={busy} disabled={!agent} onClick={() => void send()} aria-label={t("chat.send")}>
            <Send size={14} aria-hidden />
          </Button>
        )}
      </div>
    </div>
  );
}
