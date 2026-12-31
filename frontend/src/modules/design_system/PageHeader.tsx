// SPDX-License-Identifier: LicenseRef-ABPM
import { ChevronRight } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { useT } from "@/shared/i18n";

export interface Crumb {
  label: string;
  to: string;
}

/**
 * Nagłówek ekranu — pasek z akcjami w prawym górnym rogu: po lewej breadcrumb (podwidok)
 * i pasek liter listy głównej (`AlphaBar top`),
 * po prawej strony listy głównej (`Pagination top`) i akcje ekranu (główna akcja jako ostatnia, najbardziej z prawej).
 * Ekran z menu: nazwa tylko dla czytników ekranu (widać ją w menu). Bez opisów (AGENT-COMMON §7).
 * Gdy ekran nie ma ani breadcrumba, ani akcji, nie ma czego pokazywać — zostaje sam tytuł dla czytników,
 * żeby treść nie zaczynała się od pustego pasa (AGENT-COMMON §7, uwaga 13).
 */
export function PageHeader({ title, crumbs, actions, pagerSlot, lettersSlot }: { title: string; crumbs?: Crumb[]; actions?: ReactNode; /** gdy lista główna ma strony: odbiera element, do którego trafiają */ pagerSlot?: (el: HTMLElement | null) => void; /** to samo dla paska liter */ lettersSlot?: (el: HTMLElement | null) => void }) {
  const t = useT();
  if (!crumbs?.length && !actions && !pagerSlot && !lettersSlot) return <h1 className="sr-only">{title}</h1>;
  return (
    <div className="mb-4 flex min-h-9 flex-wrap items-center justify-between gap-2">
      {crumbs?.length ? (
        <nav aria-label={t("common.breadcrumb")} className="min-w-0">
          <ol className="flex flex-wrap items-center gap-1 text-sm">
            {crumbs.map((c) => (
              <li key={c.to} className="flex items-center gap-1">
                <Link to={c.to} className="text-muted hover:text-text hover:underline">
                  {c.label}
                </Link>
                <ChevronRight size={14} className="text-muted" aria-hidden />
              </li>
            ))}
            <li className="min-w-0">
              <h1 aria-current="page" className="truncate font-semibold">
                {title}
              </h1>
            </li>
          </ol>
        </nav>
      ) : (
        <h1 className="sr-only">{title}</h1>
      )}
      {lettersSlot && <div ref={lettersSlot} className="min-w-60 flex-1" />}
      {(actions || pagerSlot) && (
        <div className="ml-auto flex flex-wrap items-center justify-end gap-x-6 gap-y-2">
          {pagerSlot && <div ref={pagerSlot} />}
          {actions && <div className="flex flex-wrap items-center justify-end gap-2">{actions}</div>}
        </div>
      )}
    </div>
  );
}
