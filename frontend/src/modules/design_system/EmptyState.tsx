// SPDX-License-Identifier: LicenseRef-ABPM
import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

/** Pusta lista: ikona, jedno zdanie, opcjonalnie akcja (np. „Dodaj agenta”). */
export function EmptyState({ icon: Icon, text, action }: { icon: LucideIcon; text: string; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-3 rounded-lg border border-dashed border-border bg-surface px-6 py-12 text-center">
      <Icon size={32} className="text-muted" aria-hidden />
      <p className="text-sm text-muted">{text}</p>
      {action}
    </div>
  );
}
