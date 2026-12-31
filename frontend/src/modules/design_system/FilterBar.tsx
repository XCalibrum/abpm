// SPDX-License-Identifier: LicenseRef-ABPM
import { LayoutGrid, Search, SlidersHorizontal, Table2 } from "lucide-react";
import { useId, type ReactNode } from "react";
import { cn } from "@/shared/cn";
import { useFilterState } from "@/shared/filterState";
import { useT } from "@/shared/i18n";
import { ColumnsMenu } from "./ColumnsMenu";
import { useListView } from "./listState";
import { Segmented } from "./Segmented";
import type { TableColumn } from "./Tile";

/**
 * Pasek filtrów w jednej linii: szukanie + przycisk „Filtry”. Aktywne filtry (`active`) są podsumowane na przycisku
 * (np. „Filtry: Moje, Singleton”); szczegółowe kontrolki (`children`) rozwijają się dopiero po kliknięciu.
 * Rozwinięcie jest zapamiętane dla ekranu (ciasteczko filtrów), więc po powrocie panel jest taki sam.
 */
export function FilterBar({ search, onSearch, searchLabel, label, active, children, viewToggle, extra, columns, without }: { without?: string[]; /** przełącznik kafelki / tabela (lista z kafelkami) */ viewToggle?: boolean; /** dodatkowe przyciski w tym samym wierszu (menu widoków) */ extra?: ReactNode; /** dodatkowe kolumny tabeli tej listy (wybór w „Kolumny”) */ columns?: TableColumn[]; search: string; onSearch: (v: string) => void; searchLabel: string; label: string; active: string[]; children?: ReactNode }) {
  const t = useT();
  const [view, setView] = useListView();
  const [open, setOpen] = useFilterState("filtersOpen", false);
  const panel = useId();
  return (
    <div className="space-y-2">
      <div className="flex items-center gap-2">
        <label className="relative block min-w-0 flex-1">
          <span className="sr-only">{searchLabel}</span>
          <Search size={14} aria-hidden className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-muted" />
          <input type="search" value={search} onChange={(e) => onSearch(e.target.value)} placeholder={searchLabel} className="w-full rounded-md border border-field bg-surface py-1.5 pl-8 pr-2.5 text-sm" />
        </label>
        {children && (
        <button
          type="button"
          aria-expanded={open}
          aria-controls={panel}
          onClick={() => setOpen(!open)}
          aria-label={active.length ? `${label}: ${active.join(", ")}` : label}
          className={cn("flex min-w-0 max-w-[40%] shrink-0 items-center gap-1.5 sm:max-w-[60%] rounded-md border px-2.5 py-1.5 text-sm", active.length ? "border-accent/60 text-accent" : "border-field text-muted hover:text-text")}
        >
          <SlidersHorizontal size={14} aria-hidden className="shrink-0" />
          <span className="hidden truncate sm:inline">{active.length ? `${label}: ${active.join(", ")}` : label}</span>
          {active.length > 0 && <span aria-hidden className="sm:hidden">{active.length}</span>}
        </button>
        )}
        {extra}
        {viewToggle && view === "table" && <ColumnsMenu columns={columns} without={without} />}
        {viewToggle && (
          <Segmented<"tiles" | "table"> iconOnly label={t("list.view")} value={view} onChange={setView} options={[{ value: "tiles", label: t("list.view.tiles"), icon: LayoutGrid }, { value: "table", label: t("list.view.table"), icon: Table2 }]} />
        )}
      </div>
      {open && children && (
        <div id={panel} role="group" aria-label={label} className="space-y-2 rounded-lg border border-border bg-surface p-2.5">
          {children}
        </div>
      )}
    </div>
  );
}
