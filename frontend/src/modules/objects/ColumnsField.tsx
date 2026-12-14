// SPDX-License-Identifier: LicenseRef-ABPM
import { GripVertical } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Switch } from "@/modules/design_system";
import { useT } from "@/shared/i18n";
import type { ObjectField } from "./ObjectsPage";

/** Kolumny listy: włączone na górze w kolejności z tabeli (przeciąganie albo strzałki na uchwycie). */
export function ColumnsField({ fields, value, onChange, extra }: { fields: ObjectField[]; value: string[]; onChange: (v: string[]) => void; /** dodatkowe ustawienie wybranej kolumny */ extra?: (field: ObjectField) => ReactNode }) {
  const t = useT();
  const [drag, setDrag] = useState<string | null>(null);
  const on = value.map((k) => fields.find((f) => f.key === k)).filter((f): f is ObjectField => !!f);
  const off = fields.filter((f) => !value.includes(f.key));
  const move = (key: string, to: number) => {
    const rest = value.filter((k) => k !== key);
    rest.splice(Math.max(0, Math.min(to, rest.length)), 0, key);
    onChange(rest);
  };
  return (
    <fieldset className="space-y-1">
      <legend className="text-sm text-muted">{t("obj.view.columns")}</legend>
      <ul className="divide-y divide-border rounded-md border border-border">
        {[...on, ...off].map((f) => {
          const index = value.indexOf(f.key);
          const chosen = index >= 0;
          return (
            <li
              key={f.key}
              draggable={chosen}
              onDragStart={() => setDrag(f.key)}
              onDragEnd={() => setDrag(null)}
              onDragOver={(e) => chosen && drag && e.preventDefault()}
              onDrop={(e) => {
                e.preventDefault();
                if (drag && chosen && drag !== f.key) move(drag, index);
                setDrag(null);
              }}
              className="flex flex-wrap items-center gap-2 px-2 py-1.5"
            >
              <button
                type="button"
                disabled={!chosen}
                aria-label={t("obj.view.move", { name: f.label })}
                title={t("obj.view.move", { name: f.label })}
                onKeyDown={(e) => {
                  const step = e.key === "ArrowUp" ? -1 : e.key === "ArrowDown" ? 1 : 0;
                  if (!step) return;
                  e.preventDefault();
                  move(f.key, index + step);
                }}
                className="cursor-grab rounded p-0.5 text-muted disabled:cursor-default disabled:opacity-30"
              >
                <GripVertical size={14} aria-hidden />
              </button>
              <Switch className="min-w-0 flex-1" label={f.label} checked={chosen} onChange={(v) => onChange(v ? [...value, f.key] : value.filter((k) => k !== f.key))} />
              {chosen && extra?.(f)}
            </li>
          );
        })}
      </ul>
    </fieldset>
  );
}
