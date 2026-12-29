// SPDX-License-Identifier: LicenseRef-ABPM
import { cn } from "@/shared/cn";
import { COLUMNS_CLASS } from "./layout";

/** sekcja karty rekordu z API: układ z definicji obiektu */
export interface RecordSection {
  title: string;
  columns: number;
  keys: string[];
}
export interface RecordField {
  key: string;
  label: string;
  type: string;
  value: unknown;
}

/** Wartość pola do pokazania: lista po przecinku, tak albo nie, liczba w formacie polskim. */
export const show = (v: unknown): string => (v === null || v === undefined ? "" : typeof v === "boolean" ? (v ? "tak" : "nie") : Array.isArray(v) ? v.join(", ") : typeof v === "number" ? new Intl.NumberFormat("pl-PL", { maximumFractionDigits: 2 }).format(v) : String(v).replace(/^(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2})$/, "$1 $2"));

/** Pola rekordu tylko do odczytu w układzie obiektu: sekcje i kolumny z definicji. */
export function RecordSections({ fields, sections, wrap = false }: { fields: RecordField[]; sections?: RecordSection[]; wrap?: boolean }) {
  const byKey = new Map(fields.map((f) => [f.key, f]));
  const laid = sections ?? [{ title: "", columns: 1, keys: fields.map((f) => f.key) }];
  return (
    <>
      {laid.map((sec, k) => (
        <div key={k} className="space-y-2">
          {sec.title && <h3 className="border-b border-border pb-1 text-xs font-semibold uppercase tracking-wide text-muted">{sec.title}</h3>}
          <dl className={cn("grid gap-x-6 gap-y-2", COLUMNS_CLASS[Math.max(1, Math.min(4, sec.columns))])}>
            {sec.keys.flatMap((key) => {
              const f = byKey.get(key);
              return f
                ? [
                    <div key={f.key} className="min-w-0">
                      <dt className="text-xs text-muted">{f.label}</dt>
                      <dd className={cn("text-sm", wrap ? "whitespace-pre-wrap break-words" : "truncate")}>{show(f.value) || "—"}</dd>
                    </div>,
                  ]
                : [];
            })}
          </dl>
        </div>
      ))}
    </>
  );
}
