// SPDX-License-Identifier: LicenseRef-ABPM
import { MessageSquarePlus, Undo2, Users } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { AssistantPanel, type Assistant } from "@/modules/chat/AssistantPanel";
import type { ConversationDetail } from "@/modules/chat/chatApi";
import { Button } from "@/modules/design_system";
import { ChoiceList } from "@/modules/design_system/ChoiceList";
import { PickerDialog, type PickerSource } from "@/modules/design_system/PickerField";
import { LoginOctopus } from "@/modules/shell/LoginOctopus";
import { api } from "@/shared/api";
import { useT } from "@/shared/i18n";
import type { ProcessDetail, ProcessSpec } from "./processApi";

interface Overview {
  agent: Assistant | null;
  total: number;
  busy: boolean;
}

/** Kroki nowe albo zmienione względem wcześniejszego szkicu (treść kroku albo przejścia, które z niego wychodzą). */
export function changedSteps(before: ProcessSpec, after: ProcessSpec): ReadonlySet<string> {
  const print = (spec: ProcessSpec) => new Map(spec.steps.map((s) => [s.id, JSON.stringify([s, spec.edges.filter((e) => e.source === s.id)])]));
  const old = print(before);
  return new Set([...print(after)].filter(([id, text]) => old.get(id) !== text).map(([id]) => id));
}

/**
 * Ośmiornica w prawym dolnym rogu edytora: klik otwiera czat z agentem, który potrafi zbudować w XBPM wszystko,
 * a jego zmiany szkicu widać od razu na schemacie. Bez takiego agenta (albo prawa do zmiany procesu) jej nie ma.
 */
export function ProcessAssistant({ process, changed, beforeSend, onActivity, onWorking, onOpen, onUndo }: { process: ProcessDetail; /** agent zmienił szkic od ostatniej wiadomości */ changed: boolean; beforeSend: () => Promise<void>; onActivity: () => void; onWorking: (working: boolean) => void; onOpen: (open: boolean) => void; onUndo: () => void }) {
  const t = useT();
  const [info, setInfo] = useState<Overview | null>(null);
  const [agent, setAgent] = useState<Assistant | null>(null);
  const [open, setOpenState] = useState(false);
  const setOpen = (now: boolean) => {
    setOpenState(now);
    onOpen(now);
  };
  const [started, setStarted] = useState(false);
  const [working, setWorking] = useState(false);
  const [picking, setPicking] = useState(false);
  // kolejne „Nowa rozmowa”: zmiana numeru zakłada świeżą rozmowę
  const [round, setRound] = useState(0);
  const base = `/processes/${process.id}/assistant`;

  useEffect(() => {
    let live = true;
    api<Overview>(base).then(
      (o) => {
        if (!live) return;
        setInfo(o);
        setAgent(o.agent);
        if (o.busy) {
          // agent pracuje od poprzedniej wizyty w edytorze: zmiany mają dalej płynąć na schemat
          setStarted(true);
          setWorking(true);
          onWorking(true);
        }
      },
      () => undefined,
    );
    return () => {
      live = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- raz na proces
  }, [base]);

  const source = useMemo<PickerSource<Assistant>>(() => ({ path: `${base}/agents`, toItem: (a) => ({ id: a.agent_id, label: a.name }) }), [base]);
  const report = (now: boolean) => {
    setWorking(now);
    onWorking(now);
  };
  if (!info || !agent) return null;

  return (
    <>
      {!open && (
        <button
          type="button"
          aria-label={t("process.chat.open", { name: agent.name })}
          onClick={() => {
            setStarted(true);
            setOpen(true);
          }}
          className="save-octo-in group fixed bottom-3 right-3 z-40 flex items-end gap-1 rounded-2xl"
        >
          <span className={`mb-4 rounded-2xl border border-accent/50 bg-surface px-3 py-1.5 text-sm shadow-md ${working ? "" : "hidden group-hover:block group-focus-visible:block"}`}>{t(working ? "process.chat.working" : "process.chat.hint")}</span>
          <LoginOctopus mood={working ? "busy" : "happy"} hue={200} className="octo-small pointer-events-none h-16 w-24 shrink-0 [&_.login-octo-clickable]:pointer-events-none" />
        </button>
      )}
      {started && (
        <AssistantPanel
          id={`${process.id}-${agent.agent_id}-${round}`}
          subtitle={process.name}
          assistant={agent}
          start={() => api<ConversationDetail>(base, { method: "POST", body: { agent_id: agent.agent_id, fresh: round > 0 }, note: "save.conversation" })}
          labels={{
            builder_get_process: t("process.chat.tool.get"),
            builder_get_schema: t("process.chat.tool.schema"),
            builder_edit_process: t("process.chat.tool.edit"),
            builder_update_process: t("process.chat.tool.edit"),
          }}
          empty={t("process.chat.empty")}
          open={open}
          onClose={() => setOpen(false)}
          beforeSend={beforeSend}
          onActivity={onActivity}
          onWorking={report}
          actions={(conv, busy) => (
            <>
              {info.total > 1 && (
                <Button variant="ghost" disabled={busy} aria-label={t("process.chat.agent")} title={t("process.chat.agent")} onClick={() => setPicking(true)}>
                  <Users size={16} aria-hidden />
                </Button>
              )}
              <Button variant="ghost" disabled={busy || !conv?.messages.length} aria-label={t("process.chat.new")} title={t("process.chat.new")} onClick={() => setRound((n) => n + 1)}>
                <MessageSquarePlus size={16} aria-hidden />
              </Button>
            </>
          )}
          footer={
            changed &&
            !working && (
              <div role="status" className="flex items-center justify-between gap-2 border-t border-border px-3 py-2 text-sm">
                <span>{t("process.chat.changed")}</span>
                <Button onClick={onUndo}>
                  <Undo2 size={14} aria-hidden />
                  {t("process.chat.undo")}
                </Button>
              </div>
            )
          }
        />
      )}
      {picking && (
        <PickerDialog
          open
          onOpenChange={setPicking}
          title={t("process.chat.agent")}
          source={source}
          render={(rows) => (
            <ChoiceList
              label={t("process.chat.agent")}
              value={agent.agent_id}
              choices={rows.map((a) => ({ value: a.agent_id, label: a.name }))}
              onChange={(id) => {
                const next = rows.find((a) => a.agent_id === id);
                if (next && next.agent_id !== agent.agent_id) {
                  setAgent(next);
                  setRound(0);
                }
                setPicking(false);
              }}
            />
          )}
        />
      )}
    </>
  );
}
