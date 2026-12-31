// SPDX-License-Identifier: LicenseRef-ABPM
import { History, PanelRightClose, Send, Square } from "lucide-react";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { AgentAvatar } from "@/modules/agents/AgentAvatar";
import type { AvatarColor } from "@/modules/agents/agentsApi";
import { Button } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import { AgentAnswer, LiveAnswer, splitPrompt } from "./ChatPage";
import { ConversationHistory } from "./ConversationHistory";
import { ACTIVE, type ConversationDetail } from "./chatApi";

export interface Assistant {
  agent_id: string;
  name: string;
  color: AvatarColor;
}

/**
 * Wysuwany z prawej czat przy otwartym elemencie (zadanie manualne, proces). Panel zostaje zamontowany po zamknięciu,
 * więc odpowiedź w toku nie ginie. `start` podaje rozmowę elementu `id` (`fresh` = nowa), `actions` to przyciski
 * w nagłówku, `footer` treść nad polem wiadomości (np. propozycje zmian), `onActivity` odświeża element po pracy
 * agenta, a `onWorking` mówi, czy agent właśnie pracuje.
 */
export function AssistantPanel({
  id,
  subtitle,
  assistant,
  start,
  labels,
  empty,
  open,
  onClose,
  actions,
  footer,
  extra,
  beforeSend,
  onActivity,
  onWorking,
  send: post,
  history = true,
  onSwitch,
}: {
  id: string;
  subtitle: string;
  assistant: Assistant;
  start: () => Promise<ConversationDetail>;
  labels: Record<string, string>;
  empty: string;
  open: boolean;
  onClose: () => void;
  actions?: (conv: ConversationDetail | null, working: boolean) => ReactNode;
  footer?: ReactNode;
  /** treść pod odpowiedzią (np. co agent przeczytał i ile to kosztowało) */
  extra?: (runId: string) => ReactNode;
  beforeSend: () => Promise<void>;
  onActivity: () => void;
  onWorking?: (working: boolean) => void;
  /** własne wysyłanie wiadomości (np. ze stanem ekranu), domyślnie zwykła wiadomość rozmowy */
  send?: (conversationId: string, text: string) => Promise<unknown>;
  /** przycisk „Poprzednie rozmowy” (przy tym samym elemencie) */
  history?: boolean;
  /** człowiek wrócił do wcześniejszej rozmowy */
  onSwitch?: (conv: ConversationDetail) => void;
}) {
  const t = useT();
  const [conv, setConv] = useState<ConversationDetail | null>(null);
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [browsing, setBrowsing] = useState(false);
  const input = useRef<HTMLTextAreaElement>(null);
  const panel = useRef<HTMLElement>(null);
  const close = useRef(onClose);
  close.current = onClose;
  useEffect(() => {
    const el = panel.current;
    const onKey = (e: globalThis.KeyboardEvent) => e.key === "Escape" && close.current();
    el?.addEventListener("keydown", onKey);
    return () => el?.removeEventListener("keydown", onKey);
  }, []);
  const end = useRef<HTMLLIElement>(null);
  const title = t("assistant.title", { name: assistant.name });

  const starter = useRef(start);
  starter.current = start;
  useEffect(() => {
    let live = true;
    setConv(null);
    setError(null);
    starter.current().then(
      (c) => live && setConv(c),
      (e: unknown) => live && setError(humanMessage(e)),
    );
    return () => {
      live = false;
    };
  }, [id]);

  // treść strony odsuwa się w bok, żeby formularz był widoczny obok rozmowy (index.css)
  useEffect(() => {
    if (!open) return;
    document.body.dataset.assistant = "open";
    input.current?.focus();
    return () => {
      delete document.body.dataset.assistant;
    };
  }, [open]);

  useEffect(() => {
    end.current?.scrollIntoView?.({ block: "end" });
  }, [conv?.messages.length, open]);

  const reload = useCallback(async () => {
    if (!conv?.id) return;
    try {
      setConv(await api<ConversationDetail>(`/conversations/${conv.id}`));
    } catch (e) {
      setError(humanMessage(e));
    }
  }, [conv?.id]);
  // najświeższe `onActivity` bez zrywania strumienia odpowiedzi przy każdym renderze rodzica
  const activity = useRef(onActivity);
  activity.current = onActivity;
  const onTool = useCallback(() => activity.current(), []);
  const onDone = useCallback(() => {
    void reload();
    activity.current();
  }, [reload]);

  const active = conv?.messages.find((m) => ACTIVE.includes(m.status)) ?? null;

  const working = busy || !!active;
  const report = useRef(onWorking);
  report.current = onWorking;
  // rozmowa jeszcze się wczytuje: nie wiadomo, czy agent pracuje
  const known = !!conv || !!error;
  useEffect(() => {
    if (known) report.current?.(working);
  }, [known, working]);

  const pick = async (conversationId: string) => {
    setBrowsing(false);
    setError(null);
    try {
      const next = await api<ConversationDetail>(`/conversations/${conversationId}`);
      setConv(next);
      onSwitch?.(next);
    } catch (e) {
      setError(humanMessage(e));
    }
  };

  const send = async () => {
    if (busy || !conv || active || !text.trim()) return;
    setBusy(true);
    setError(null);
    try {
      await beforeSend(); // agent ma widzieć to, co człowiek właśnie zmienił
      if (post) await post(conv.id, text);
      else await api(`/conversations/${conv.id}/messages`, { method: "POST", body: { text, attachment_ids: [] } });
      setText("");
      await reload();
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };

  return createPortal(
    <aside
      aria-label={title}
      ref={panel}
      data-assistant-panel
      className={cn(
        "fixed bottom-0 right-0 top-0 z-50 flex w-full flex-col sm:w-[26rem] border-l border-border bg-surface shadow-2xl",
        "transition-[transform,visibility] duration-300 ease-out motion-reduce:transition-none",
        open ? "visible translate-x-0" : "invisible translate-x-full",
      )}
    >
      <header className="flex items-center gap-2.5 border-b border-border p-3">
        <AgentAvatar id={assistant.agent_id} name={assistant.name} color={assistant.color} size={32} />
        <div className="min-w-0 flex-1">
          <h2 className="truncate text-sm font-semibold">{assistant.name}</h2>
          <p className="truncate text-xs text-muted">{subtitle}</p>
        </div>
        {history && (
          <Button variant="ghost" disabled={!conv || working} aria-label={t("assistant.history")} title={t("assistant.history")} onClick={() => setBrowsing(true)}>
            <History size={16} aria-hidden />
          </Button>
        )}
        {actions?.(conv, working)}
        <Button variant="ghost" aria-label={t("assistant.close")} title={t("assistant.close")} onClick={onClose}>
          <PanelRightClose size={16} aria-hidden />
        </Button>
      </header>
      <ol aria-label={t("chat.messages")} className="min-h-0 flex-1 space-y-4 overflow-y-auto overflow-x-hidden p-3">
        {conv && !conv.messages.length && <li className="py-8 text-center text-sm text-muted">{empty}</li>}
        {conv?.messages.map((m) => (
          <li key={m.id} className="space-y-2">
            <div className="ml-auto w-fit max-w-[90%] rounded-lg bg-accent/10 px-3 py-2">
              <p className="whitespace-pre-wrap break-words text-sm">{splitPrompt(m.prompt).text}</p>
            </div>
            <div className="min-w-0 break-words">{ACTIVE.includes(m.status) ? <LiveAnswer run={m} labels={labels} onDone={onDone} onTool={onTool} /> : <AgentAnswer run={m} labels={labels} />}</div>
            {!ACTIVE.includes(m.status) && extra?.(m.id)}
          </li>
        ))}
        <li ref={end} aria-hidden />
      </ol>
      {footer}
      <div className="space-y-2 border-t border-border p-3">
        {error && (
          <p role="alert" className="rounded-md border border-danger/50 bg-danger/10 px-3 py-1.5 text-sm text-danger">
            {error}
          </p>
        )}
        <div className="flex">
          <label htmlFor={`assistant-${id}`} className="sr-only">
            {t("chat.input")}
          </label>
          <textarea
            ref={input}
            id={`assistant-${id}`}
            rows={2}
            value={text}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                void send();
              }
            }}
            placeholder={t("assistant.placeholder")}
            className="min-w-0 flex-1 resize-none rounded-md border border-field bg-surface px-3 py-2 text-sm"
          />
        </div>
        <div className="flex justify-end">
          {active ? (
            <Button aria-label={t("chat.stop")} onClick={() => void api(`/runs/${active.id}/cancel`, { method: "POST" }).catch(() => undefined)}>
              <Square size={14} aria-hidden />
            </Button>
          ) : (
            <Button variant="primary" busy={busy} disabled={!conv} onClick={() => void send()} aria-label={t("chat.send")}>
              <Send size={14} aria-hidden />
            </Button>
          )}
        </div>
      </div>
      {browsing && conv && <ConversationHistory conversationId={conv.id} onPick={(next) => void pick(next)} onClose={() => setBrowsing(false)} />}
    </aside>,
    document.body,
  );
}
