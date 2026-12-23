// SPDX-License-Identifier: LicenseRef-ABPM
/** Tabela rekordów (lista obiektu i listy powiązane): kolumny z hiperłączami, zaznaczanie wielu i „Uruchom proces”. */
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useT } from "@/shared/i18n";
import { FileValue } from "@/modules/forms";
import { asFileRef, displayValue, type ObjectField } from "./ObjectsPage";
import { RunForRecord } from "./RunForRecord";

export interface RecordItem {
  id: string;
  data: Record<string, unknown>;
  updated_at: string;
}

export type Refs = Record<string, Record<string, string>>;

export interface TableColumn {
  field: ObjectField;
  /** adres hiperłącza komórki (`null` = zwykła wartość) */
  to?: (r: RecordItem) => string | null;
}

export const recordPath = (objectId: string, recordId: string) => `/config/objects/${objectId}/data/${recordId}`;

export interface Selection {
  /** id zaznaczonego rekordu → jego nazwa */
  selected: Map<string, string>;
  set: (records: [string, string][], on: boolean) => void;
  clear: () => void;
}

/** Zaznaczenie trwa przez strony listy, a zmiana `resetKey` (widok, filtr, rekord) je czyści. */
export function useSelection(resetKey: string): Selection {
  const [selected, setSelected] = useState<Map<string, string>>(() => new Map());
  useEffect(() => setSelected(new Map()), [resetKey]);
  const set = useCallback(
    (records: [string, string][], on: boolean) =>
      setSelected((prev) => {
        const next = new Map(prev);
        for (const [id, name] of records) if (on) next.set(id, name);
        else next.delete(id);
        return next;
      }),
    [],
  );
  const clear = useCallback(() => setSelected(new Map()), []);
  return { selected, set, clear };
}

function Cell({ column, record, refs }: { column: TableColumn; record: RecordItem; refs?: Record<string, string> }) {
  const { field, to } = column;
  const value = record.data[field.key];
  const file = field.type === "file" ? asFileRef(value) : null;
  if (file) return <FileValue file={file} />;
  const text = displayValue(field, value, refs);
  const href = to?.(record);
  return href ? (
    <Link to={href} className="link">
      {text || "…"}
    </Link>
  ) : (
    <>{text}</>
  );
}

export function RecordTable({
  label,
  objectId,
  columns,
  items,
  refs,
  name,
  selection,
  runnable,
}: {
  label: string;
  objectId: string;
  columns: TableColumn[];
  items: RecordItem[];
  refs: Refs;
  name: (r: RecordItem) => string;
  selection: Selection;
  /** przycisk „Uruchom proces” przy wierszu i zaznaczanie wielu */
  runnable: boolean;
}) {
  const t = useT();
  const picked = items.filter((r) => selection.selected.has(r.id)).length;
  const pair = (r: RecordItem): [string, string] => [r.id, name(r)];
  const box = (r: RecordItem) => (
    <input type="checkbox" className="h-4 w-4 shrink-0" aria-label={t("record.select", { name: name(r) })} checked={selection.selected.has(r.id)} onChange={(e) => selection.set([pair(r)], e.target.checked)} />
  );
  return (
    <div className="overflow-hidden rounded-lg border border-border">
      <ul className="divide-y divide-border sm:hidden">
        {items.map((r) => (
          <li key={r.id} className="flex items-center gap-2 pr-2">
            {runnable && <span className="flex pl-3">{box(r)}</span>}
            <Link to={recordPath(objectId, r.id)} className="block min-w-0 flex-1 space-y-0.5 px-3 py-2 text-sm hover:bg-raised">
              {columns.slice(0, 4).map(({ field }) => (
                <span key={field.key} className="block truncate">
                  <span className="text-muted">{field.label}: </span>
                  {/* cały wiersz jest odnośnikiem, więc plik tylko z nazwy (bez zagnieżdżonego linku) */}
                  {displayValue(field, r.data[field.key], refs[field.key])}
                </span>
              ))}
            </Link>
            {runnable && <RunForRecord compact objectId={objectId} recordId={r.id} name={name(r)} />}
          </li>
        ))}
      </ul>
      <table className="hidden w-full table-fixed text-left text-sm sm:table" aria-label={label}>
        <thead className="bg-raised text-xs text-muted">
          <tr>
            {runnable && (
              <th scope="col" className="w-10 px-3 py-2">
                <input
                  type="checkbox"
                  className="h-4 w-4"
                  aria-label={t("record.select_page")}
                  checked={picked > 0 && picked === items.length}
                  ref={(el) => {
                    if (el) el.indeterminate = picked > 0 && picked < items.length;
                  }}
                  onChange={(e) => selection.set(items.map(pair), e.target.checked)}
                />
              </th>
            )}
            {columns.map(({ field }) => (
              <th key={field.key} scope="col" className="truncate px-3 py-2 font-medium">
                {field.label}
              </th>
            ))}
            {runnable && (
              <th scope="col" className="w-14 px-3 py-2">
                <span className="sr-only">{t("record.run")}</span>
              </th>
            )}
          </tr>
        </thead>
        <tbody className="divide-y divide-border">
          {items.map((r) => (
            <tr key={r.id} className="hover:bg-raised">
              {runnable && <td className="px-3 py-2">{box(r)}</td>}
              {columns.map((c) => (
                <td key={c.field.key} className="truncate px-3 py-2">
                  <Cell column={c} record={r} refs={refs[c.field.key]} />
                </td>
              ))}
              {runnable && (
                <td className="px-2 py-1 text-right">
                  <RunForRecord compact objectId={objectId} recordId={r.id} name={name(r)} />
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
