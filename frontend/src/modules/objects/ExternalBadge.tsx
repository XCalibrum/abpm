// SPDX-License-Identifier: LicenseRef-ABPM
import { Plug } from "lucide-react";
import { useT } from "@/shared/i18n";

/** Obiekt zewnętrzny: dane są w innym systemie i czytamy je na żywo. Zielony jak „Połączony” przy usługach wyzwalających. */
export function ExternalBadge() {
  const t = useT();
  return (
    <span title={t("obj.ext.badge_hint")} className="inline-flex w-fit shrink-0 items-center gap-1.5 rounded-full border border-success/50 bg-success/10 px-2.5 py-0.5 text-xs font-medium text-success">
      <Plug size={12} aria-hidden />
      {t("obj.ext.badge")}
    </span>
  );
}
