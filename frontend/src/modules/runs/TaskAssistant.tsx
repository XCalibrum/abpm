// SPDX-License-Identifier: LicenseRef-ABPM
import { Check, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { AgentControl, AgentPickerDialog, InSlot } from "@/modules/chat/AgentControl";
import { AgentWorking } from "@/modules/chat/AgentWorking";
import { AssistantPanel, type Assistant } from "@/modules/chat/AssistantPanel";
import { useOwnAssistant } from "@/modules/view_assistant/screen";
import type { ConversationDetail } from "@/modules/chat/chatApi";
import { CornerOctopus } from "@/modules/chat/CornerOctopus";
import { Button } from "@/modules/design_system";
import type { Values } from "@/modules/forms";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import type { ObjectEdits } from "./ObjectFormTask";
import type { HumanTask, TaskProposal } from "./runsApi";

// jeden otwarty panel naraz, także gdy na liście jest wiele zadań
let openTask: string | null = null;
const listeners = new Set<() => void>();
const setOpenTask = (id: string | null) => {
  openTask = id;
  listeners.forEach((l) => l());
};
const subscribe = (l: () => void) => {
  listeners.add(l);
  return () => void listeners.delete(l);
};

const SAVE_DELAY = 700;

type Records = Record<string, Record<string, Values>>;

/**
 * Szkic zadania z asystentem: to, co wpisuje człowiek, idzie na serwer (agent to widzi), a zmiany przyjęte przez
 * człowieka z propozycji agenta wracają do formularza. Przyjmowane są tylko nowsze wersje, więc pisanie nie ginie.
 */
export function useTaskDraft(task: HumanTask, setValues: (fn: (v: Values) => Values) => void, setEdits: (fn: (e: Record<string, ObjectEdits>) => Record<string, ObjectEdits>) => void) {
  // szkic zapisuje się przy każdym zadaniu manualnym: agenta można wybrać w dowolnej chwili
  const enabled = task.kind === "manual";
  const [live, setLive] = useState(task);
  useEffect(() => setLive(task), [task]);
  const seen = useRef(task.draft?.rev ?? 0);
  useEffect(() => {
    const draft = live.draft;
    if (!draft?.rev || draft.rev <= seen.current) return;
    const from = seen.current;
    seen.current = draft.rev;
    const values = Object.entries(draft.agent?.values ?? {}).filter(([, rev]) => rev > from);
    if (values.length) setValues((v) => ({ ...v, ...Object.fromEntries(values.map(([k]) => [k, draft.values?.[k]])) }));
    const records = Object.entries(draft.agent?.records ?? {});
    if (records.length)
      setEdits((e) => {
        const next = { ...e };
        for (const [element, rows] of records)
          for (const [id, fields] of Object.entries(rows))
            for (const [key, rev] of Object.entries(fields))
              if (rev > from) next[element] = { ...next[element], [id]: { ...next[element]?.[id], [key]: draft.records?.[element]?.[id]?.[key] } };
        return next;
      });
  }, [live, setValues, setEdits]);

  const pending = useRef<{ values: Values; records: Records }>({ values: {}, records: {} });
  const timer = useRef<number | undefined>(undefined);
  const flush = useCallback(async () => {
    clearTimeout(timer.current);
    const body = pending.current;
    if (!Object.keys(body.values).length && !Object.keys(body.records).length) return;
    pending.current = { values: {}, records: {} };
    await api(`/tasks/${task.id}/draft`, { method: "PATCH", body, note: "save.draft" }).catch(() => undefined);
  }, [task.id]);
  useEffect(() => () => void flush(), [flush]);
  const schedule = () => {
    clearTimeout(timer.current);
    timer.current = window.setTimeout(() => void flush(), SAVE_DELAY);
  };
  const changed = (before: Values, after: Values) => Object.fromEntries(Object.entries(after).filter(([k, v]) => JSON.stringify(before[k]) !== JSON.stringify(v)));

  return {
    live,
    setLive,
    flush,
    saveValues(before: Values, after: Values) {
      if (!enabled) return;
      Object.assign(pending.current.values, changed(before, after));
      schedule();
    },
    saveRecords(element: string, before: ObjectEdits, after: ObjectEdits) {
      if (!enabled) return;
      for (const [id, row] of Object.entries(after)) {
        const diff = changed(before[id] ?? {}, row);
        if (Object.keys(diff).length) {
          const rows = (pending.current.records[element] ??= {});
          rows[id] = { ...rows[id], ...diff };
        }
      }
      schedule();
    },
    refresh: () => void api<HumanTask>(`/tasks/${task.id}`).then(setLive, () => undefined),
  };
}

/** Propozycja agenta: co dokładnie się zmieni (pole, było, będzie) i decyzja człowieka. */
function Proposal({ proposal, busy, onDecide }: { proposal: TaskProposal; busy: boolean; onDecide: (accept: boolean) => void }) {
  const t = useT();
  const show = (v: string) => v || t("assistant.proposal.blank");
  return (
    <section aria-label={t("assistant.proposal.title")} className="space-y-2 rounded-lg border border-warning/60 bg-warning/10 p-3">
      <h3 className="text-sm font-semibold">{t("assistant.proposal.title")}</h3>
      <ul className="space-y-1.5">
        {proposal.changes.map((c, i) => (
          <li key={i} className="rounded-md bg-surface px-2 py-1.5 text-sm">
            <p className="break-words font-medium">{c.field}</p>
            <p className="whitespace-pre-wrap break-words text-xs text-muted">
              {t("assistant.proposal.before")}: {show(c.before)}
            </p>
            <p className="whitespace-pre-wrap break-words">
              <span className="text-xs text-muted">{t("assistant.proposal.after")}: </span>
              {show(c.after)}
            </p>
          </li>
        ))}
      </ul>
      <div className="flex flex-wrap gap-2">
        <Button variant="primary" busy={busy} onClick={() => onDecide(true)}>
          <Check size={14} aria-hidden />
          {t("assistant.proposal.accept")}
        </Button>
        <Button disabled={busy} onClick={() => onDecide(false)}>
          <X size={14} aria-hidden />
          {t("assistant.proposal.reject")}
        </Button>
      </div>
    </section>
  );
}

/** Ikona agenta do pomocy przy zadaniu (w `slot`, czyli w nagłówku karty) i jego czat z propozycjami do akceptacji. */
export function TaskAssistant({ draft, slot }: { draft: ReturnType<typeof useTaskDraft>; slot?: HTMLElement | null }) {
  const t = useT();
  const task = draft.live;
  const open = useSyncExternalStore(subscribe, () => openTask) === task.id;
  const [started, setStarted] = useState(false);
  const [busy, setBusy] = useState(false);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [info, setInfo] = useState<{ agent: Assistant | null; total: number } | null>(null);
  const [picked, setPicked] = useState<Assistant | null>(null);
  const [picking, setPicking] = useState(false);
  useEffect(() => {
    let live = true;
    api<{ agent: Assistant | null; total: number }>(`/tasks/${task.id}/assistant`).then(
      (r) => live && setInfo(r),
      () => undefined,
    );
    return () => {
      live = false;
    };
  }, [task.id]);
  useEffect(
    () => () => {
      if (openTask === task.id) setOpenTask(null);
    },
    [task.id],
  );
  const assistant = picked ?? info?.agent ?? task.assistant ?? null;
  useOwnAssistant(!!assistant || !!info?.total);
  // bez asystenta i bez agentów do wyboru (albo bez prawa ich uruchamiania) nie ma czego pokazać
  if (!assistant && !info?.total) return null;
  const waiting = (task.proposals ?? []).filter((p) => p.status === "pending");

  const decide = async (id: string, accept: boolean) => {
    setBusy(true);
    setError(null);
    try {
      await draft.flush();
      draft.setLive(await api<HumanTask>(`/tasks/${task.id}/proposals/${id}`, { method: "POST", body: { accept } }));
    } catch (e) {
      setError(humanMessage(e));
      draft.refresh();
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <InSlot slot={slot}>
        <AgentControl
          agent={assistant}
          label={t("assistant.title", { name: assistant?.name ?? "" })}
          open={open}
          canPick={(info?.total ?? 0) > 1}
          onToggle={() => {
            setStarted(true);
            setOpenTask(open ? null : task.id);
          }}
          onPick={() => setPicking(true)}
        />
      </InSlot>
      {working && open && assistant && <AgentWorking name={assistant.name} />}
      {!open && (
        <CornerOctopus
          working={working}
          hint={t("assistant.octopus")}
          busyText={t("assistant.octopus.working")}
          onOpen={() => {
            if (!assistant) return setPicking(true);
            setStarted(true);
            setOpenTask(task.id);
          }}
        />
      )}
      {waiting.length > 0 && (
        <button
          type="button"
          className="rounded bg-warning/15 px-2 py-0.5 text-xs text-warning"
          onClick={() => {
            setStarted(true);
            setOpenTask(task.id);
          }}
        >
          {t("assistant.proposal.waiting", { count: waiting.length })}
        </button>
      )}
      {picking && (
        <AgentPickerDialog
          path={`/tasks/${task.id}/assistant/agents`}
          value={assistant?.agent_id ?? null}
          onClose={() => setPicking(false)}
          onPick={(next) => {
            setPicked(next);
            setStarted(true);
            setOpenTask(task.id);
          }}
        />
      )}
      {started && assistant && (
        <AssistantPanel
          history={false}
          key={assistant.agent_id}
          id={`${task.id}-${assistant.agent_id}`}
          subtitle={task.title}
          assistant={assistant}
          start={() => api<ConversationDetail>(`/tasks/${task.id}/conversation`, { method: "POST", body: { agent_id: assistant.agent_id }, note: "save.conversation" })}
          labels={{ task_get: t("assistant.tool.get"), task_propose: t("assistant.tool.propose"), task_read: t("assistant.tool.read") }}
          empty={t(task.kind === "manual" ? "assistant.empty" : "assistant.empty.read")}
          open={open}
          onClose={() => setOpenTask(null)}
          beforeSend={draft.flush}
          onActivity={draft.refresh}
          onWorking={setWorking}
          footer={
            (waiting.length > 0 || error) && (
              <div className="max-h-[45%] shrink-0 space-y-2 overflow-y-auto overflow-x-hidden border-t border-border p-3">
                {error && (
                  <p role="alert" className="text-sm text-danger">
                    {error}
                  </p>
                )}
                {waiting.map((p) => (
                  <Proposal key={p.id} proposal={p} busy={busy} onDecide={(accept) => void decide(p.id, accept)} />
                ))}
              </div>
            )
          }
        />
      )}
    </>
  );
}
