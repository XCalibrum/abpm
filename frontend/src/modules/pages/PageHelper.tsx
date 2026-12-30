// SPDX-License-Identifier: LicenseRef-ABPM
import { Bot, MessageSquarePlus, Undo2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { InSlot } from "@/modules/chat/AgentControl";
import { AgentWorking } from "@/modules/chat/AgentWorking";
import { AssistantPanel, type Assistant } from "@/modules/chat/AssistantPanel";
import type { ConversationDetail } from "@/modules/chat/chatApi";
import { CornerOctopus } from "@/modules/chat/CornerOctopus";
import { useOwnAssistant } from "@/modules/view_assistant/screen";
import { Button } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";

interface Overview {
  agent: Assistant | null;
  busy: boolean;
}

/**
 * Pomocnik w edytorze strony: przycisk w nagłówku (`slot`) otwiera rozmowę obok płótna. Agent zmienia szkic, więc przed
 * pierwszą wiadomością strona musi być zapisana (`save` zwraca jej id, także dla nowej strony).
 */
export function PageHelper({ slot, pageId, name, needsSave, canUndo, save, beforeSend, onActivity, onWorking, onUndo }: { slot: HTMLElement | null; /** pusty = strona jeszcze niezapisana */ pageId: string; name: string; needsSave: boolean; canUndo: boolean; save: () => Promise<string>; beforeSend: () => Promise<void>; onActivity: () => void; onWorking: (working: boolean) => void; onUndo: () => void }) {
  const t = useT();
  const [urlParams, setUrlParams] = useSearchParams();
  const [info, setInfo] = useState<Overview | null>(null);
  const [open, setOpen] = useState(false);
  const [started, setStarted] = useState(false);
  const [working, setWorking] = useState(false);
  const [opening, setOpening] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // kolejne „Nowa rozmowa”: zmiana numeru zakłada świeżą rozmowę
  const [round, setRound] = useState(0);
  const report = useRef(onWorking);
  report.current = onWorking;

  useEffect(() => {
    let live = true;
    api<Overview>(`/page-helper?page_id=${pageId}`).then(
      (o) => {
        if (!live) return;
        setInfo(o);
        if (o.busy) {
          // agent pracuje od poprzedniej wizyty w edytorze: zmiany mają dalej płynąć na płótno
          setStarted(true);
          setWorking(true);
          report.current(true);
        }
      },
      () => undefined,
    );
    return () => {
      live = false;
    };
  }, [pageId]);

  const show = () => {
    setStarted(true);
    setOpen(true);
  };
  // po zapisaniu nowej strony adres się zmienia i rozmowa ma się otworzyć od razu
  useEffect(() => {
    if (!pageId || urlParams.get("helper") !== "1") return;
    show();
    setUrlParams(
      (p) => {
        p.delete("helper");
        return p;
      },
      { replace: true },
    );
  }, [pageId, urlParams, setUrlParams]);

  const toggle = async () => {
    if (open) return setOpen(false);
    setError(null);
    if (!pageId || needsSave) {
      setOpening(true);
      try {
        await save();
      } catch (e) {
        return setError(humanMessage(e));
      } finally {
        setOpening(false);
      }
    }
    if (pageId) show();
  };

  const agent = info?.agent;
  // na jednym ekranie jedna ośmiornica: pomocnik strony zastępuje tę z ekranu, także przy nowej stronie
  useOwnAssistant(!!agent);
  if (!agent) return null;

  return (
    <>
      <InSlot slot={slot}>
        <Button variant="secondary" busy={opening} aria-expanded={open} onClick={() => void toggle()}>
          <Bot size={16} aria-hidden />
          {t("pages.helper.button")}
        </Button>
        {error && (
          <p role="alert" className="w-full text-right text-sm text-danger">
            {error}
          </p>
        )}
      </InSlot>
      {open && working && <AgentWorking name={agent.name} />}
      {!open && <CornerOctopus working={working} hint={t("pages.helper.octopus")} busyText={t("pages.helper.working")} onOpen={() => void toggle()} />}
      {started && pageId && (
        <AssistantPanel
          id={`page-${pageId}-${round}`}
          subtitle={name}
          assistant={agent}
          start={() => api<ConversationDetail>(`/page-helper/${pageId}`, { method: "POST", body: { fresh: round > 0 }, note: "save.conversation" })}
          labels={{
            builder_get_page: t("pages.helper.tool.read"),
            builder_get_schema: t("pages.helper.tool.schema"),
            builder_edit_page: t("pages.helper.tool.edit"),
            builder_create_page: t("pages.helper.tool.subpage"),
            builder_set_page_style: t("pages.helper.tool.style"),
            builder_create_object: t("pages.helper.tool.data"),
            builder_publish_object: t("pages.helper.tool.data"),
            builder_save_record: t("pages.helper.tool.record"),
          }}
          empty={t("pages.helper.empty")}
          open={open}
          onClose={() => setOpen(false)}
          beforeSend={beforeSend}
          onActivity={onActivity}
          onWorking={(now) => {
            setWorking(now);
            report.current(now);
          }}
          actions={(conv, busy) => (
            <Button variant="ghost" disabled={busy || !conv?.messages.length} aria-label={t("pages.helper.new_chat")} title={t("pages.helper.new_chat")} onClick={() => setRound((n) => n + 1)}>
              <MessageSquarePlus size={16} aria-hidden />
            </Button>
          )}
          footer={
            canUndo &&
            !working && (
              <div role="status" className="flex items-center justify-between gap-2 border-t border-border px-3 py-2 text-sm">
                <span>{t("pages.helper.changed")}</span>
                <Button onClick={onUndo}>
                  <Undo2 size={14} aria-hidden />
                  {t("pages.helper.undo")}
                </Button>
              </div>
            )
          }
        />
      )}
    </>
  );
}
