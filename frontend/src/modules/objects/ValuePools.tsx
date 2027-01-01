// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Po lewej wartości pola, po prawej pule (wartości pola sterującego albo typy). Wartość przeciąga się do puli,
 * a bez myszy: klik w wartość i „Dodaj tutaj” w puli. Jedna wartość może leżeć w wielu pulach.
 */
import { GripVertical, Plus, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Button } from "@/modules/design_system";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import type { ObjectOption } from "./ObjectsPage";
import { usePointerDrag } from "./usePointerDrag";

export function ValuePools({ valuesLabel, values, pools, assigned, onChange, narrowed, onReset, readOnly = false }: {
  valuesLabel: string;
  values: ObjectOption[];
  pools: ObjectOption[];
  assigned: (pool: string) => string[];
  onChange: (pool: string, next: string[]) => void;
  /** typy obiektu: pula bez własnej listy ma wszystko, `onReset` wraca do tego stanu */
  narrowed?: (pool: string) => boolean;
  onReset?: (pool: string) => void;
  readOnly?: boolean;
}) {
  const t = useT();
  const [picked, setPicked] = useState<string | null>(null);
  const label = (key: string) => values.find((v) => v.key === key)?.label ?? key;
  const add = (pool: string, value: string) => {
    const now = assigned(pool);
    if (!now.includes(value)) onChange(pool, values.map((v) => v.key).filter((k) => k === value || now.includes(k)));
  };
  const drag = usePointerDrag<string>("[data-pool]", (value, target) => add(target.dataset.pool!, value));
  const pickedRef = useRef(picked);
  pickedRef.current = picked;
  useEffect(() => {
    if (picked === null) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setPicked(null);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [picked]);

  return (
    <div className="grid gap-3 md:grid-cols-[minmax(10rem,16rem)_1fr]">
      <section aria-label={valuesLabel} className="h-fit space-y-1.5 rounded-lg border border-border bg-raised/40 p-3 md:sticky md:top-3">
        <h3 className="text-xs font-semibold uppercase tracking-wide text-muted">{valuesLabel}</h3>
        <ul className="flex flex-wrap gap-1.5 md:flex-col">
          {values.map((v) => (
            <li key={v.key}>
              <button
                type="button"
                disabled={readOnly}
                aria-pressed={picked === v.key}
                onPointerDown={(e) => drag.arm(e, v.key, v.label)}
                onClick={() => setPicked(picked === v.key ? null : v.key)}
                className={cn(
                  "flex w-full touch-none select-none items-center gap-1.5 rounded-md border bg-surface px-2 py-1.5 text-left text-sm shadow-sm",
                  !readOnly && "cursor-grab hover:border-accent",
                  picked === v.key ? "border-accent ring-2 ring-accent/40" : "border-border",
                )}
              >
                {!readOnly && <GripVertical size={14} aria-hidden className="shrink-0 text-muted" />}
                <span className="break-words">{v.label}</span>
              </button>
            </li>
          ))}
        </ul>
      </section>
      <div className="grid content-start gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {pools.map((pool) => {
          const own = assigned(pool.key);
          const custom = narrowed?.(pool.key);
          return (
            <section key={pool.key} data-pool={pool.key} aria-label={pool.label} className={cn("flex min-w-0 flex-col gap-2 rounded-lg border-2 border-dashed p-3 transition-colors", drag.over === pool.key ? "border-accent bg-accent/10" : "border-border bg-surface")}>
              <header className="flex flex-wrap items-center justify-between gap-1">
                <h3 className="break-words text-sm font-semibold">{pool.label}</h3>
                {!readOnly && (
                  <span className="flex gap-1">
                    {onReset ? (
                      custom && <Button variant="ghost" aria-label={t("obj.pool.reset_in", { name: pool.label })} onClick={() => onReset(pool.key)}>{t("obj.pool.all")}</Button>
                    ) : (
                      <Button variant="ghost" aria-label={t("obj.pool.all_in", { name: pool.label })} onClick={() => onChange(pool.key, values.map((v) => v.key))}>{t("obj.pool.all")}</Button>
                    )}
                    {own.length > 0 && <Button variant="ghost" aria-label={t("obj.pool.clear_in", { name: pool.label })} onClick={() => onChange(pool.key, [])}>{t("obj.pool.clear")}</Button>}
                  </span>
                )}
              </header>
              {narrowed && !custom && <p className="text-xs text-muted">{t("obj.pool.everything")}</p>}
              <ul className="flex min-h-9 flex-wrap gap-1.5">
                {own.map((key) => (
                  <li key={key} className="flex max-w-full items-center gap-1 rounded-full border border-accent/50 bg-accent/10 py-0.5 pl-2.5 pr-1 text-sm">
                    <span className="break-words">{label(key)}</span>
                    {!readOnly && (
                      <button type="button" aria-label={t("obj.pool.remove", { value: label(key), name: pool.label })} onClick={() => onChange(pool.key, own.filter((k) => k !== key))} className="grid h-5 w-5 shrink-0 place-items-center rounded-full text-muted hover:bg-raised hover:text-danger">
                        <X size={12} aria-hidden />
                      </button>
                    )}
                  </li>
                ))}
                {own.length === 0 && <li className="text-xs text-muted">{t("obj.pool.empty")}</li>}
              </ul>
              {picked !== null && !own.includes(picked) && (
                <Button
                  aria-label={t("obj.pool.add", { value: label(picked), name: pool.label })}
                  onClick={() => {
                    add(pool.key, picked);
                    setPicked(null);
                  }}
                >
                  <Plus size={14} aria-hidden />
                  {t("obj.pool.here")}
                </Button>
              )}
            </section>
          );
        })}
      </div>
      {drag.ghost}
    </div>
  );
}
