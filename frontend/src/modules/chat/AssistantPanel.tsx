// SPDX-License-Identifier: LicenseRef-ABPM
import { PanelRightClose, Send, Square } from "lucide-react";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { AgentAvatar } from "@/modules/agents/AgentAvatar";
import type { AvatarColor } from "@/modules/agents/agentsApi";
import { Button } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import { AgentAnswer, LiveAnswer, splitPrompt } from "./ChatPage";
import { ACTIVE, type ConversationDetail } from "./chatApi";

export interface Assistant {
  agent_id: string;
  name: string;
  color: AvatarColor;
}

/**
 * Wysuwany z prawej czat z asystentem zadania manualnego. Panel zostaje zamontowany po zamknięciu, więc odpowiedź
 * w toku nie ginie. `footer` to propozycje zmian czekające na zgodę, `onActivity` odświeża zadanie po pracy agenta.
 */
export function AssistantPanel({ taskId, taskTitle, assistant, open, onClose, footer, beforeSend, onActivity }: { taskId: string; taskTitle: string; assistant: Assistant; open: boolean; onClose: () => void; footer?: ReactNode; beforeSend: () => Promise<void>; onActivity: () => void }) {
  const t = useT();
  const [conv, setConv] = useState<ConversationDetail | null>(null);
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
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
  const labels = { task_get: t("assistant.tool.get"), task_propose: t("assistant.tool.propose") };
  const title = t("assistant.title", { name: assistant.name });

  useEffect(() => {
    api<ConversationDetail>(`/tasks/${taskId}/conversation`, { method: "POST", note: "save.conversation" }).then(setConv, (e: unknown) => setError(humanMessage(e)));
  }, [taskId]);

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

  const send = async () => {
    if (busy || !conv || active || !text.trim()) return;
    setBusy(true);
    setError(null);
    try {
      await beforeSend(); // agent ma widzieć to, co właśnie wpisano w formularzu
      await api(`/conversations/${conv.id}/messages`, { method: "POST", body: { text, attachment_ids: [] } });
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
      className={cn(
        "fixed bottom-0 right-0 top-0 z-50 flex w-[26rem] max-w-full flex-col border-l border-border bg-surface shadow-2xl",
        "transition-[transform,visibility] duration-300 ease-out motion-reduce:transition-none",
        open ? "visible translate-x-0" : "invisible translate-x-full",
      )}
    >
      <header className="flex items-center gap-2.5 border-b border-border p-3">
        <AgentAvatar id={assistant.agent_id} name={assistant.name} color={assistant.color} size={32} />
        <div className="min-w-0 flex-1">
          <h2 className="truncate text-sm font-semibold">{assistant.name}</h2>
          <p className="truncate text-xs text-muted">{taskTitle}</p>
        </div>
        <Button variant="ghost" aria-label={t("assistant.close")} title={t("assistant.close")} onClick={onClose}>
          <PanelRightClose size={16} aria-hidden />
        </Button>
      </header>
      <ol aria-label={t("chat.messages")} className="min-h-0 flex-1 space-y-4 overflow-y-auto overflow-x-hidden p-3">
        {conv && !conv.messages.length && <li className="py-8 text-center text-sm text-muted">{t("assistant.empty")}</li>}
        {conv?.messages.map((m) => (
          <li key={m.id} className="space-y-2">
            <div className="ml-auto w-fit max-w-[90%] rounded-lg bg-accent/10 px-3 py-2">
              <p className="whitespace-pre-wrap break-words text-sm">{splitPrompt(m.prompt).text}</p>
            </div>
            <div className="min-w-0 break-words">{ACTIVE.includes(m.status) ? <LiveAnswer run={m} labels={labels} onDone={onDone} onTool={onTool} /> : <AgentAnswer run={m} labels={labels} />}</div>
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
        <div className="flex items-end gap-2">
          <label htmlFor={`assistant-${taskId}`} className="sr-only">
            {t("chat.input")}
          </label>
          <textarea
            ref={input}
            id={`assistant-${taskId}`}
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
    </aside>,
    document.body,
  );
}
