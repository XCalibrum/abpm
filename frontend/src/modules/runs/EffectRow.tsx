// SPDX-License-Identifier: LicenseRef-ABPM
import { CircleStop } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Button } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { formatTime, formatWait } from "./runsFormat";
import type { RunEffect } from "./runsApi";

const TONE: Record<RunEffect["outcome"], string> = {
  waiting: "bg-accent/10 text-accent",
  sending: "bg-accent/10 text-accent",
  done: "bg-success/10 text-success",
  uncertain: "bg-warning/10 text-warning",
  stopped: "bg-raised text-muted",
  unsent: "bg-danger/10 text-danger",
};

/** „Wyjdzie o 14:05, za 3 min 20 s”. Odlicza sam, bez pytania serwera. */
function Leaves({ at }: { at: string }) {
  const t = useT();
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);
  const left = new Date(at).getTime() - now;
  return <p className="text-xs font-medium">{left > 0 ? t("effects.leaves", { at: formatTime(at), left: formatWait(left) }) : t("effects.leaving")}</p>;
}

/** Jeden skutek. `canDecide` daje przyciski: zatrzymanie czekającego i rozstrzygnięcie niepewnego. */
export function EffectRow({ effect, canDecide, onChange, runLink }: { effect: RunEffect; canDecide: boolean; onChange: () => void; runLink?: boolean }) {
  const t = useT();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const post = async (path: string, body?: Record<string, unknown>) => {
    setBusy(true);
    setError(null);
    try {
      await api(`/effects/${effect.id}/${path}`, { method: "POST", body });
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
      onChange();
    }
  };
  return (
    <li className="space-y-1 rounded-lg border border-border px-3 py-2 text-sm">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <span className="min-w-0 flex-1 basis-40 break-words">
          <span className="font-medium">{effect.title}</span> <span className="text-muted">({effect.kind === "mail" ? t("effects.mail") : effect.service_name})</span>
        </span>
        {effect.environment && <span className="rounded border border-border px-1.5 py-0.5 text-[10px] font-semibold text-muted">{t(`svc.environment.${effect.environment}`)}</span>}
        <span className="rounded bg-raised px-1.5 py-0.5 text-[10px] text-muted">{t(`effects.class.${effect.effect_class}`)}</span>
        <span className={`rounded px-1.5 py-0.5 text-[10px] ${TONE[effect.outcome]}`}>{t(`effects.outcome.${effect.outcome}`)}</span>
      </div>
      {effect.outcome === "waiting" && effect.send_at && <Leaves at={effect.send_at} />}
      <p className="break-words text-xs text-muted">{[formatTime(effect.started_at), effect.step_title, effect.status != null && t("effects.http", { status: effect.status }), t("effects.number", { number: effect.id.slice(0, 8) })].filter(Boolean).join(" · ")}</p>
      {effect.error && <p className="break-words text-xs">{effect.error}</p>}
      {error && (
        <p role="alert" className="break-words text-xs text-danger">
          {error}
        </p>
      )}
      {effect.args && effect.args !== "{}" && (
        <details>
          <summary className="cursor-pointer text-xs text-muted hover:text-text">{t("effects.args")}</summary>
          <pre className="mt-1 whitespace-pre-wrap break-all text-xs">{effect.args}</pre>
          {effect.args_truncated && <p className="text-xs text-muted">{t("effects.args_truncated")}</p>}
        </details>
      )}
      {runLink && effect.process_run_id && (
        <Link to={`/runs/${effect.process_run_id}`} className="block text-xs link">
          {t("effects.open_run")}
        </Link>
      )}
      {canDecide && effect.outcome === "waiting" && (
        <Button busy={busy} aria-label={`${t("effects.stop")}: ${effect.title}`} onClick={() => void post("stop")}>
          <CircleStop size={14} aria-hidden />
          {t("effects.stop")}
        </Button>
      )}
      {canDecide && effect.undecided && (
        <div role="group" aria-label={t("effects.decide", { title: effect.title })} className="flex flex-wrap items-center gap-2">
          <span className="text-xs">{t("effects.decide.question")}</span>
          <Button busy={busy} onClick={() => void post("resolve", { happened: true })}>
            {t("effects.decide.yes")}
          </Button>
          <Button busy={busy} onClick={() => void post("resolve", { happened: false })}>
            {t("effects.decide.no")}
          </Button>
        </div>
      )}
    </li>
  );
}
