// SPDX-License-Identifier: LicenseRef-ABPM
import type { LucideIcon } from "lucide-react";
import { useRef, type KeyboardEvent } from "react";
import { cn } from "@/shared/cn";
import { chip, CHIPS } from "./chips";

export interface SegmentedOption<T extends string> {
  value: T;
  label: string;
  icon?: LucideIcon;
}

/** Kolor TŁA zaznaczenia: `accent` (niebieski), `success` (zielony), `warning` (bursztynowy) — różne pola mają swoje tło. */
export type SegmentedTone = "accent" | "success" | "warning";

const TONE_BG: Record<SegmentedTone, string> = {
  accent: "bg-accent/20",
  success: "bg-success/20",
  warning: "bg-warning/20",
};

/** Wybór jednej z kilku opcji widocznych naraz (zamiast `<select>`): `radiogroup`, strzałki zmieniają wybór. */
export function Segmented<T extends string>({
  value,
  options,
  onChange,
  label,
  iconOnly,
  tone = "accent",
  chips,
  showLabel,
}: {
  value: T;
  options: SegmentedOption<T>[];
  onChange: (next: T) => void;
  label: string;
  /** tylko ikony (opcje muszą je mieć); nazwa zostaje w `aria-label` i `title` */
  iconOnly?: boolean;
  /** kolor zaznaczenia: niebieski / zielony / bursztynowy (domyślnie niebieski) */
  tone?: SegmentedTone;
  /** wygląd filtra w panelu: osobne przyciski, jak w filtrach z wieloma wartościami */
  chips?: boolean;
  /** nazwa widoczna nad opcjami, nie tylko dla czytników */
  showLabel?: boolean;
}) {
  const refs = useRef<(HTMLButtonElement | null)[]>([]);
  const onKey = (e: KeyboardEvent, index: number) => {
    const step = e.key === "ArrowRight" || e.key === "ArrowDown" ? 1 : e.key === "ArrowLeft" || e.key === "ArrowUp" ? -1 : 0;
    if (!step) return;
    e.preventDefault();
    const next = (index + step + options.length) % options.length;
    const option = options[next];
    if (!option) return;
    onChange(option.value);
    refs.current[next]?.focus();
  };
  const group = (
    <div role="radiogroup" aria-label={label} className={chips ? CHIPS : "inline-flex flex-wrap rounded-md border border-border bg-raised p-0.5"}>
      {options.map((o, i) => {
        const selected = o.value === value;
        const Icon = o.icon;
        return (
          <button
            key={o.value}
            ref={(el) => {
              refs.current[i] = el;
            }}
            type="button"
            role="radio"
            {...(iconOnly && Icon ? { "aria-label": o.label, title: o.label } : {})}
            aria-checked={selected}
            tabIndex={selected ? 0 : -1}
            onClick={() => onChange(o.value)}
            onKeyDown={(e) => onKey(e, i)}
            className={chips ? chip(selected) : cn(
              "inline-flex items-center gap-1.5 rounded py-1 text-sm transition-colors",
              iconOnly && Icon ? "px-2" : "px-3",
              selected ? cn("font-medium text-text", TONE_BG[tone]) : "text-muted hover:text-text",
            )}
          >
            {Icon && <Icon size={14} aria-hidden />}
            {!(iconOnly && Icon) && o.label}
          </button>
        );
      })}
    </div>
  );
  if (!showLabel) return group;
  return (
    <div className="flex flex-col items-start gap-1">
      <span aria-hidden className="text-sm text-muted">{label}</span>
      {group}
    </div>
  );
}
