// SPDX-License-Identifier: LicenseRef-ABPM
import type { ReactNode } from "react";
import { cn } from "@/shared/cn";
import { ProgressIndicator } from "./ProgressIndicator";

/** Ponowny odczyt danych, które już widać: stara treść zostaje przygaszona, a nad nią stoi loader. Przy wysokiej treści
 *  (długa tabela, galeria) loader trzyma się widocznej części ekranu. Treść dalej przyjmuje kliknięcia. */
export function LoadingOver({ active, step, className = "space-y-4", children }: { active: boolean; step?: string; className?: string; children: ReactNode }) {
  return (
    <div className="relative" aria-busy={active || undefined}>
      <div className={cn(className, "transition-opacity", active && "opacity-40")}>{children}</div>
      {active && (
        <div className="pointer-events-none absolute inset-0 z-10 flex items-start justify-center">
          <div className="sticky top-[40vh]">
            <ProgressIndicator active step={step} compact />
          </div>
        </div>
      )}
    </div>
  );
}
