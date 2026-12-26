// SPDX-License-Identifier: LicenseRef-ABPM
import { useT } from "@/shared/i18n";
import { usePresence } from "./usePresence";

/** Dyskretny znacznik „X edytuje” przy elemencie. Sygnał, nie blokada. Nic nie rysuje, gdy nikogo nie ma. */
export type PresenceKind = "process" | "agent" | "task" | "skill" | "knowledge" | "object" | "page" | "form_template";

export function PresenceMark({ kind, id, announce = true }: { kind: PresenceKind; id: string; announce?: boolean }) {
  const t = useT();
  const others = usePresence(kind, id, announce);
  if (others.length === 0) return null;
  const names = others.map((o) => o.name).join(", ");
  return (
    <span role="status" className="inline-flex items-center gap-1.5 rounded-full border border-accent/40 px-2 py-0.5 text-xs text-muted">
      <span aria-hidden className="h-2 w-2 rounded-full bg-accent" />
      {others.length === 1 ? t("presence.editing", { name: names }) : t("presence.editing_many", { names })}
    </span>
  );
}
