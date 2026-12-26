// SPDX-License-Identifier: LicenseRef-ABPM
import { Hand, Undo2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { InSlot } from "@/modules/chat/AgentControl";
import { Button, ConfirmDialog } from "@/modules/design_system";
import { PresenceMark } from "@/modules/presence";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { useElementLive } from "@/shared/live";
import { formatTime } from "./runsFormat";
import type { ClaimView } from "./runsApi";

/** co ile ms przyjmujący pulsuje (przyjęcie wygasa po 30 min bez pulsu), a pozostali sprawdzają, czy wygasło */
export const CLAIM_BEAT_MS = 60_000;
/** po tylu ms bez ruchu myszy i klawiatury puls ustaje */
const IDLE_MS = 10 * 60_000;

/**
 * „Biorę to” nad zadaniem: kto je ma i od kiedy, oddanie i przejęcie po potwierdzeniu. Zadanie, które może
 * rozstrzygnąć tylko jedna osoba, niczego tu nie pokazuje.
 */
export function ClaimBar({ taskId, typing, slot }: { taskId: string; /** ta osoba coś już w zadaniu wpisała: inni zobaczą, że nad nim pracuje */ typing: boolean; /** nagłówek karty na przycisk przyjęcia */ slot?: HTMLElement | null }) {
  const t = useT();
  const [view, setView] = useState<ClaimView | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [asking, setAsking] = useState(false);
  const base = `/tasks/${taskId}/claim`;
  const load = useCallback(() => {
    api<ClaimView>(base).then(setView, () => undefined);
  }, [base]);
  useEffect(load, [load]);
  useElementLive("task", taskId, load);

  const mine = !!view?.claim?.mine;
  useEffect(() => {
    let active = Date.now();
    const touch = () => {
      active = Date.now();
    };
    window.addEventListener("pointerdown", touch, true);
    window.addEventListener("keydown", touch, true);
    const timer = setInterval(() => {
      if (!mine) load();
      else if (document.visibilityState !== "hidden" && Date.now() - active < IDLE_MS) api<ClaimView>(`${base}/renew`, { method: "POST" }).then(setView, () => undefined);
    }, CLAIM_BEAT_MS);
    return () => {
      clearInterval(timer);
      window.removeEventListener("pointerdown", touch, true);
      window.removeEventListener("keydown", touch, true);
    };
  }, [mine, base, load]);

  const act = (method: "POST" | "DELETE", takeFrom?: string) => {
    setError(null);
    setAsking(false);
    api<ClaimView>(base, { method, ...(method === "POST" ? { body: takeFrom ? { take_from: takeFrom } : {} } : {}) }).then(setView, (e: unknown) => {
      setError(humanMessage(e));
      load();
    });
  };

  if (!view || view.status !== "open") return null;
  const { claim } = view;
  const offer = view.shared && view.can_decide;
  return (
    <div className="flex flex-wrap items-center gap-2 text-sm empty:hidden">
      {claim && <span className="text-muted">{claim.mine ? t("claim.mine", { time: formatTime(claim.since) }) : t("claim.other", { name: claim.name, time: formatTime(claim.since) })}</span>}
      <InSlot slot={slot}>
        {!claim && offer && (
          <Button variant="ghost" aria-label={t("claim.take")} title={t("claim.take")} onClick={() => act("POST")}>
            <Hand size={16} aria-hidden />
          </Button>
        )}
        {claim?.mine && (
          <Button variant="ghost" aria-label={t("claim.release")} title={t("claim.release")} onClick={() => act("DELETE")}>
            <Undo2 size={16} aria-hidden />
          </Button>
        )}
        {claim && !claim.mine && view.can_decide && (
          <Button variant="ghost" aria-label={t("claim.take_over")} title={t("claim.take_over")} onClick={() => setAsking(true)}>
            <Hand size={16} aria-hidden />
          </Button>
        )}
      </InSlot>
      <PresenceMark kind="task" id={taskId} announce={typing} />
      {error && (
        <span role="alert" className="text-danger">
          {error}
        </span>
      )}
      {claim && !claim.mine && (
        <ConfirmDialog open={asking} onOpenChange={setAsking} title={t("claim.take_over_title")} message={t("claim.take_over_confirm", { name: claim.name })} confirmLabel={t("claim.take_over")} onConfirm={() => act("POST", claim.user_id)} />
      )}
    </div>
  );
}
