// SPDX-License-Identifier: LicenseRef-ABPM
import { CheckSquare2, Circle, CircleDot, Square, type LucideIcon } from "lucide-react";
import type { CSSProperties } from "react";
import { cn } from "@/shared/cn";
import type { Row, TableColumn } from "./formModel";

export interface TableLook {
  show_header?: boolean;
  striped?: boolean;
  compact?: boolean;
}

const WIDTH = { narrow: "minmax(0,0.6fr)", auto: "minmax(0,1fr)", wide: "minmax(0,2fr)" } as const;
const ALIGN = { left: "text-left", center: "text-center", right: "text-right" } as const;

/** Wartość komórki wg formatu kolumny (tekst, liczba, data, link, plakietka). */
function Cell({ column, value }: { column: TableColumn; value: string }) {
  if (value === "") return <span className="text-muted">—</span>;
  switch (column.format ?? "text") {
    case "number":
      return <span className="tabular-nums">{value}</span>;
    case "date": {
      const d = new Date(value);
      return <span>{Number.isNaN(d.getTime()) ? value : d.toLocaleDateString("pl-PL")}</span>;
    }
    case "link":
      return /^https?:\/\//i.test(value) ? (
        <a href={value} target="_blank" rel="noreferrer" className="break-all text-accent underline" onClick={(e) => e.stopPropagation()}>
          {value.replace(/^https?:\/\//i, "")}
        </a>
      ) : (
        <span>{value}</span>
      );
    case "badge":
      return <span className="inline-block rounded-full bg-accent/10 px-2 py-0.5 text-xs font-medium text-accent">{value}</span>;
    default:
      return <span>{value}</span>;
  }
}

/**
 * Tabela jako siatka (bez `<table>` i bez poziomego przewijania): nagłówek na szerokich ekranach, a na wąskich
 * każda komórka podpisana nazwą kolumny. Wiersze mogą być zaznaczane (radio / pole wyboru) albo tylko do odczytu.
 */
export function TableView({ columns, rows, selected = [], mode, look, label, onToggle }: { columns: TableColumn[]; rows: Row[]; selected?: number[]; mode: "none" | "one" | "many"; look?: TableLook; label: string; onToggle?: (index: number) => void }) {
  const picking = mode !== "none";
  const grid: CSSProperties = { gridTemplateColumns: `${picking ? "1.25rem " : ""}${columns.map((c) => WIDTH[c.width ?? "auto"]).join(" ")}` };
  const compact = !!look?.compact;
  const Mark: Record<"on" | "off", LucideIcon> = mode === "many" ? { on: CheckSquare2, off: Square } : { on: CircleDot, off: Circle };
  const rowPad = compact ? "py-1" : "py-2";
  return (
    <div role={mode === "many" ? "group" : mode === "one" ? "radiogroup" : undefined} aria-label={label} className="overflow-hidden rounded-lg border border-border">
      {look?.show_header !== false && (
        <div aria-hidden className="hidden gap-3 border-b border-border bg-raised px-3 py-2 text-[11px] font-semibold uppercase tracking-wide text-muted sm:grid" style={grid}>
          {picking && <span />}
          {columns.map((c) => (
            <span key={c.key} className={cn("truncate", ALIGN[c.align ?? "left"])}>
              {c.label}
            </span>
          ))}
        </div>
      )}
      <ul className="divide-y divide-border">
        {rows.map((row, i) => {
          const picked = selected.includes(i);
          const body = (
            <div className={cn("grid items-center gap-x-3 gap-y-0.5 px-3 text-sm sm:[grid-template-columns:var(--cols)]", rowPad)} style={{ "--cols": grid.gridTemplateColumns } as CSSProperties}>
              {picking && (
                <span aria-hidden className={cn("hidden sm:block", picked ? "text-accent" : "text-muted")}>
                  {picked ? <Mark.on size={16} /> : <Mark.off size={16} />}
                </span>
              )}
              {columns.map((c) => (
                <span key={c.key} className={cn("min-w-0 break-words", ALIGN[c.align ?? "left"])}>
                  <span className="mr-1 text-xs text-muted sm:hidden">{c.label}:</span>
                  <Cell column={c} value={row[c.key] ?? ""} />
                </span>
              ))}
            </div>
          );
          const tone = cn(look?.striped !== false && i % 2 === 1 && !picked && "bg-raised/40", picked && "bg-accent/10");
          return (
            <li key={i} className={tone}>
              {picking ? (
                <button type="button" role={mode === "many" ? "checkbox" : "radio"} aria-checked={picked} onClick={() => onToggle?.(i)} className="block w-full text-left hover:bg-accent/5">
                  {body}
                </button>
              ) : (
                body
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
