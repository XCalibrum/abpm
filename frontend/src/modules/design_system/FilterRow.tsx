// SPDX-License-Identifier: LicenseRef-ABPM
import type { ReactNode } from "react";

/** Jeden filtr w panelu filtrów: nazwa po lewej (na telefonie nad), kontrolka obok. Każdy filtr wygląda tak samo. */
export function FilterRow({ label, children }: { /** bez nazwy: sam przełącznik z własnym podpisem */ label?: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-1 text-sm sm:flex-row sm:items-center sm:gap-3">
      <span className={label ? "shrink-0 text-muted sm:w-40" : "hidden shrink-0 sm:block sm:w-40"}>{label}</span>
      <div className="flex min-w-0 flex-1 flex-wrap items-center gap-2">{children}</div>
    </div>
  );
}
