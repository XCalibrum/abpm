// SPDX-License-Identifier: LicenseRef-ABPM
import { Hourglass } from "lucide-react";
import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";

/**
 * Długa operacja (reguła UI 7.6): klepsydra, czas trwania i opis bieżącego kroku.
 * ``blocking`` zasłania interfejs i wyłącza go z fokusu (``inert``); po ``timeoutSeconds``
 * pokazuje komunikat o braku odpowiedzi. Czytnik ekranu ogłasza tylko zmiany kroku/stanu,
 * nie każdą sekundę.
 */
let blockers = 0;

/** Wyłącza #root z fokusu; kilka równoczesnych blokad zdejmuje ``inert`` dopiero po ostatniej. */
function blockInterface(): () => void {
  const root = document.getElementById("root");
  blockers += 1;
  root?.setAttribute("inert", "");
  return () => {
    blockers -= 1;
    if (blockers === 0) root?.removeAttribute("inert");
  };
}

export interface ProgressIndicatorProps {
  active: boolean;
  step?: string;
  blocking?: boolean;
  timeoutSeconds?: number;
  timeoutMessage?: string;
  /** jedna niska linia, np. nad treścią odczytywaną od nowa */
  compact?: boolean;
}

export function ProgressIndicator({ active, step, blocking = false, timeoutSeconds, timeoutMessage, compact = false }: ProgressIndicatorProps) {
  const t = useT();
  const [elapsed, setElapsed] = useState(0);

  useEffect(() => {
    if (!active) {
      setElapsed(0);
      return;
    }
    const started = Date.now();
    const id = setInterval(() => setElapsed(Math.floor((Date.now() - started) / 1000)), 1000);
    return () => clearInterval(id);
  }, [active]);

  useEffect(() => {
    if (!active || !blocking) return;
    return blockInterface();
  }, [active, blocking]);

  if (!active) return null;
  const timedOut = timeoutSeconds !== undefined && elapsed >= timeoutSeconds;

  const body = (
    <div className={cn("flex items-center rounded-lg border border-border bg-surface text-sm shadow-glow", compact ? "gap-2 px-3 py-1" : "gap-3 px-4 py-3", timedOut && "border-warning")}>
      <Hourglass size={compact ? 14 : 18} className={cn("text-accent", !timedOut && "animate-hourglass")} aria-hidden />
      <div className={cn("min-w-0", compact && "flex items-baseline gap-2 whitespace-nowrap")}>
        <p role="status" aria-live="polite" className="font-medium" data-testid="progress-status">
          {timedOut ? timeoutMessage ?? t("errors.generic") : step ?? t("common.loading")}
        </p>
        <p className="text-xs text-muted" aria-hidden>
          <span data-testid="elapsed">{elapsed}</span> s
        </p>
      </div>
    </div>
  );

  if (!blocking) return body;
  return createPortal(
    <div className="fixed inset-0 z-[1900] grid place-items-center bg-black/50 backdrop-blur-[1px]" aria-busy="true" role="presentation">
      {body}
    </div>,
    document.body,
  );
}
