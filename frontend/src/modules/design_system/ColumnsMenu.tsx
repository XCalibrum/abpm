// SPDX-License-Identifier: LicenseRef-ABPM
import { Columns3, GripVertical } from "lucide-react";
import { useRef, useState, type KeyboardEvent } from "react";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import { Button } from "./Button";
import { BASE_COLUMNS, shownColumns, useListColumns } from "./listState";
import { Popover } from "./Popover";
import type { TableColumn } from "./Tile";

/** `id` przeniesione na miejsce `target` (reszta się przesuwa). */
export function moveColumn(order: string[], id: string, target: string): string[] {
  const from = order.indexOf(id);
  const to = order.indexOf(target);
  if (from < 0 || to < 0 || from === to) return order;
  const next = order.filter((x) => x !== id);
  next.splice(to, 0, id);
  return next;
}

/**
 * „Kolumny” w widoku tabeli: włączanie i kolejność (przeciągnięcie wiersza albo Alt + strzałka). Nazwa i akcje są
 * zawsze. Widoczne kolumny stoją na górze w swojej kolejności, ukryte pod nimi.
 */
export function ColumnsMenu({ columns, without }: { columns?: TableColumn[]; without?: string[] }) {
  const t = useT();
  const [saved, save] = useListColumns();
  const [dragged, setDragged] = useState("");
  const boxes = useRef(new Map<string, HTMLInputElement>());
  const shown = shownColumns(saved, columns).filter((id) => !without?.includes(id));
  const labels: Record<string, string> = { description: t("list.col.description"), info: t("list.col.info"), created: t("audit.created"), updated: t("audit.updated") };
  for (const c of columns ?? []) labels[c.id] = c.label;
  const all = [...BASE_COLUMNS, ...(columns ?? []).map((c) => c.id)].filter((id) => !without?.includes(id));
  const rows = [...shown, ...all.filter((id) => !shown.includes(id))];
  const toggle = (id: string, on: boolean) => save(on ? [...shown, id] : shown.filter((x) => x !== id));
  const onKey = (e: KeyboardEvent, id: string) => {
    const step = e.key === "ArrowUp" ? -1 : e.key === "ArrowDown" ? 1 : 0;
    const target = shown[shown.indexOf(id) + step];
    if (!e.altKey || !step || !shown.includes(id)) return;
    e.preventDefault();
    if (!target) return;
    save(moveColumn(shown, id, target));
    setTimeout(() => boxes.current.get(id)?.focus(), 0);
  };
  return (
    <Popover label={t("list.columns")} trigger={<Columns3 size={14} aria-hidden />}>
      {() => (
        <>
          <ul aria-label={t("list.columns")} className="space-y-0.5">
            {rows.map((id) => {
              const on = shown.includes(id);
              return (
                <li
                  key={id}
                  draggable={on}
                  onDragStart={(e) => {
                    e.dataTransfer?.setData("text/plain", id);
                    setDragged(id);
                  }}
                  onDragOver={(e) => on && dragged && e.preventDefault()}
                  onDrop={(e) => {
                    e.preventDefault();
                    if (dragged) save(moveColumn(shown, dragged, id));
                    setDragged("");
                  }}
                  onDragEnd={() => setDragged("")}
                  className={cn("flex items-center gap-2 rounded-md px-1 py-1 hover:bg-raised", on && "cursor-grab", dragged === id && "opacity-50")}
                >
                  <GripVertical size={14} aria-hidden className={cn("shrink-0 text-muted", !on && "invisible")} />
                  <label className="flex min-w-0 flex-1 cursor-pointer items-center gap-2">
                    <input
                      ref={(el) => {
                        if (el) boxes.current.set(id, el);
                      }}
                      type="checkbox"
                      className="h-4 w-4 shrink-0"
                      checked={on}
                      title={on ? t("list.columns.move") : undefined}
                      onChange={(e) => toggle(id, e.target.checked)}
                      onKeyDown={(e) => onKey(e, id)}
                    />
                    <span className="break-words">{labels[id]}</span>
                  </label>
                </li>
              );
            })}
          </ul>
          {saved !== null && (
            <Button variant="ghost" onClick={() => save(null)}>
              {t("list.columns.reset")}
            </Button>
          )}
        </>
      )}
    </Popover>
  );
}
