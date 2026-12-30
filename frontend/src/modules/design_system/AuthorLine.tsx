// SPDX-License-Identifier: LicenseRef-ABPM
import { Info } from "lucide-react";
import type { ReactNode } from "react";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import { Card } from "./Card";

/** Twórca i ostatni edytujący tak, jak zwraca je API (`identity.library.audit_dict`). */
export interface AuditInfo {
  created_by?: { id: string; name: string } | null;
  updated_by?: { id: string; name: string } | null;
  created_at?: string;
  updated_at?: string;
}

const day = (iso?: string) => (iso ? new Date(iso).toLocaleDateString("pl-PL") : "");
const full = (iso?: string) => (iso ? new Date(iso).toLocaleString("pl-PL", { dateStyle: "short", timeStyle: "short" }) : "");

/** Jeden wiersz „Utworzył: Jan Kowalski, 12.11.2026”; bez nazwy (usunięty użytkownik) zostaje sama data. */
function text(label: string, who: { name: string } | null | undefined, when: string): string {
  return [label + ":", [who?.name, when].filter(Boolean).join(", ")].join(" ");
}

/** Dwa wiersze na kafelku: twórca i ostatnio zmieniający. Długi wiersz zawija się. */
export function AuthorLine({ audit, className }: { audit: AuditInfo; className?: string }) {
  const t = useT();
  if (!audit.created_at) return null;
  const created = text(t("audit.created"), audit.created_by, day(audit.created_at));
  const updated = text(t("audit.updated"), audit.updated_by, day(audit.updated_at));
  return (
    <span className={cn("mt-2 flex min-w-0 flex-col gap-0.5 border-t border-border pt-1.5 text-[11px] leading-4 text-muted", className)}>
      <span className="break-words">{created}</span>
      <span className="break-words">{updated}</span>
    </span>
  );
}

/** Karta „Informacje” w szczegółach elementu: kto i kiedy utworzył oraz zmienił (z godziną).
 *  ``extra`` dopina dodatkowe wiersze (para dt/dd) do tej samej siatki; karta pokaże się,
 *  gdy jest samo ``extra`` (np. agent nie ma jeszcze pola ``created_at``). */
export function AuditCard({ audit, extra }: { audit: AuditInfo; extra?: ReactNode }) {
  const t = useT();
  if (!audit.created_at && !extra) return null;
  return (
    <Card title={t("audit.info")} icon={Info} collapseKey="audit-info">
      <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
        {audit.created_at && (
          <>
            <dt className="text-muted">{t("audit.created")}</dt>
            <dd>{[audit.created_by?.name, full(audit.created_at)].filter(Boolean).join(", ")}</dd>
            <dt className="text-muted">{t("audit.updated")}</dt>
            <dd>{[audit.updated_by?.name, full(audit.updated_at)].filter(Boolean).join(", ")}</dd>
          </>
        )}
        {extra}
      </dl>
    </Card>
  );
}
