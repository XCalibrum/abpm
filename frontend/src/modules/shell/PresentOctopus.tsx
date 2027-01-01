// SPDX-License-Identifier: LicenseRef-ABPM
import { X } from "lucide-react";
import { useLocation } from "react-router-dom";
import { RichTextView } from "@/modules/design_system";
import { LAYER_TOP } from "@/modules/design_system/modalLayer";
import { ListenButton, showPresented, usePresented } from "@/modules/guides";
import { api } from "@/shared/api";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import { useSpotlightLeave } from "@/shared/spotlight";
import { LoginOctopus } from "./LoginOctopus";

/**
 * Krok „Prezentuj” przewodnika: po przejściu na wskazany ekran ośmiornica w lewym dolnym rogu mówi tekstem autora
 * przewodnika. Dymek zostaje, aż użytkownik go zamknie („x”) albo potwierdzi, że rozumie (zaznacza krok jako zrobiony).
 */
export function PresentOctopus({ lifted }: { lifted: boolean }) {
  const t = useT();
  const shown = usePresented();
  useSpotlightLeave(useLocation().pathname);
  if (!shown) return null;
  const close = () => showPresented(null);
  return (
    <div
      role="dialog"
      aria-label={shown.title}
      style={{ zIndex: LAYER_TOP }}
      className={cn("save-octo-in fixed left-2 flex max-w-[calc(100vw-1rem)] items-end gap-1", lifted ? "bottom-16" : "bottom-2")}
    >
      <LoginOctopus mood="happy" hue={200} className="octo-small pointer-events-none h-14 w-20 shrink-0 [&_.login-octo-clickable]:pointer-events-none" />
      <div className="relative mb-4 max-h-[60vh] w-80 max-w-full overflow-y-auto overflow-x-hidden rounded-2xl border border-accent/50 bg-surface p-3 pr-8 text-sm shadow-xl">
        <span className="absolute -left-1 bottom-3 h-2 w-2 rotate-45 border-b border-l border-accent/50 bg-surface" aria-hidden />
        <button type="button" className="absolute right-1.5 top-1.5 rounded p-1 text-muted hover:bg-raised hover:text-text" aria-label={t("guides.present.close")} title={t("guides.present.close")} onClick={close}>
          <X size={14} aria-hidden />
        </button>
        <p className="mb-1 font-semibold">{shown.title}</p>
        <RichTextView value={shown.text} />
        <div className="mt-2 flex items-center justify-between gap-2">
          <button
            type="button"
            className="rounded-md border border-accent/60 px-2 py-1 text-xs font-medium text-accent hover:bg-accent/10"
          onClick={() => {
            void api(`/guides/${shown.guideId}/steps/${shown.stepId}/done`, { method: "POST" }).catch(() => undefined);
            close();
          }}
        >
          {t("guides.present.understood")}
        </button>
          {shown.listen && <ListenButton key={`${shown.guideId}:${shown.stepId}`} guideId={shown.guideId} stepId={shown.stepId} />}
        </div>
      </div>
    </div>
  );
}
