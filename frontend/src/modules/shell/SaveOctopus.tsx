// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useRef, useState } from "react";
import { Check, Loader2, TriangleAlert, X } from "lucide-react";
import { LAYER_TOP } from "@/modules/design_system/modalLayer";
import { cn } from "@/shared/cn";
import { hasKey, useT } from "@/shared/i18n";
import { isCritterLook, useLook, usePhoto } from "@/shared/look";
import { dismissSaveStatus, useSaveStatus } from "@/shared/saveStatus";
import { LoginOctopus, type OctoMood } from "./LoginOctopus";

/**
 * Mała ośmiornica w lewym dolnym rogu: skacze, gdy leci zapis w tle, a dymek mówi, czy się udał.
 * Znika, gdy nic się nie dzieje. Błąd zostaje dłużej i da się go zamknąć kliknięciem.
 */
/** Czas odpłynięcia, zgodny z `save-octo-out` w index.css. */
const SWIM_OUT_MS = 600;

/** Kolejny odcień o kąt złoty od poprzedniego: każde wypłynięcie ma wyraźnie inny kolor. */
let lastHue = Math.floor(Math.random() * 360);
const nextHue = () => (lastHue = (lastHue + 137 + Math.floor(Math.random() * 20)) % 360);

export function SaveOctopus({ lifted }: { lifted: boolean }) {
  const t = useT();
  const look = useLook();
  const neuro = look === "neuro";
  const photo = usePhoto();
  const live = useSaveStatus();
  // ostatni widoczny stan zostaje na czas odpływania, potem ośmiornica znika z drzewa
  const [shown, setShown] = useState(live);
  const [leaving, setLeaving] = useState(false);
  const [hue, setHue] = useState(nextHue);
  const present = useRef(false); // ośmiornica jest na ekranie i nie odpływa
  useEffect(() => {
    if (live.phase !== "idle") {
      // nowy kolor tylko przy ponownym wypłynięciu, nie w trakcie jednego pokazu
      if (!present.current) setHue(nextHue());
      present.current = true;
      setShown(live);
      setLeaving(false);
      return;
    }
    present.current = false;
    setLeaving(true);
    const id = window.setTimeout(() => setShown(live), SWIM_OUT_MS);
    return () => window.clearTimeout(id);
  }, [live]);
  const status = live.phase === "idle" ? shown : live;
  if (status.phase === "idle") return null;
  const mood: OctoMood = status.phase === "saving" ? "busy" : status.phase === "saved" ? "happy" : "oops";
  const failed = status.phase === "failed";
  // notka operacji (np. „Przeczytano”) ma primero nad ogólnym „Zapisane!”
  const savedText = status.phase === "saved" && status.note && hasKey(status.note) ? t(status.note) : t("save.saved");
  return (
    <div
      role={failed ? "alert" : "status"}
      aria-live="polite"
      style={{ zIndex: LAYER_TOP }}
      className={cn("fixed left-2 flex max-w-[calc(100vw-1rem)] items-end gap-1", leaving ? "save-octo-out" : "save-octo-in", lifted ? "bottom-16" : "bottom-2", !failed && "pointer-events-none")}
    >
      <LoginOctopus mood={mood} hue={hue} className={cn("pointer-events-none shrink-0 [&_.login-octo-clickable]:pointer-events-none", photo || isCritterLook(look) ? "h-14 w-12" : neuro ? "h-20 w-28" : isCritterLook(look) ? "h-14 w-12" : "octo-small h-9 w-14")} />
      <div
        key={status.phase}
        className={cn(
          "save-bubble relative mb-3 flex max-w-64 items-center gap-1.5 rounded-2xl border px-2.5 py-1 text-xs shadow-md",
          failed ? "border-red-300 bg-red-50 text-red-800" : "border-border bg-surface text-text",
        )}
      >
        <span className="absolute -left-1 bottom-2 h-2 w-2 rotate-45 border-b border-l border-inherit bg-inherit" aria-hidden />
        {status.phase === "saving" && <Loader2 size={12} className="animate-spin text-accent" aria-hidden />}
        {status.phase === "saved" && <Check size={12} className="text-green-600" aria-hidden />}
        {failed && <TriangleAlert size={12} className="shrink-0" aria-hidden />}
        <span className="min-w-0 [overflow-wrap:anywhere]">{status.phase === "saving" ? t("save.saving") : status.phase === "saved" ? savedText : t("save.failed", { message: status.message })}</span>
        {failed && (
          <button type="button" className="rounded p-0.5 hover:bg-red-100" aria-label={t("common.close")} onClick={dismissSaveStatus}>
            <X size={12} aria-hidden />
          </button>
        )}
      </div>
    </div>
  );
}
