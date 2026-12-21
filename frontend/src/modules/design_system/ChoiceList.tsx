// SPDX-License-Identifier: LicenseRef-ABPM
import { Check } from "lucide-react";
import { useRef, type KeyboardEvent, type ReactNode } from "react";
import { cn } from "@/shared/cn";

export interface Choice {
  value: string;
  label: string;
  detail?: ReactNode;
  /** podpowiedź po najechaniu (np. opis agenta) */
  title?: string;
}

/** Pionowa lista jednokrotnego wyboru (np. istniejące poświadczenie) — `radiogroup`, strzałki. */
export function ChoiceList({ label, value, choices, onChange }: { label: string; value: string | null; choices: Choice[]; onChange: (v: string) => void }) {
  const refs = useRef<(HTMLButtonElement | null)[]>([]);
  const current = Math.max(
    0,
    choices.findIndex((c) => c.value === value),
  );
  const onKey = (e: KeyboardEvent, i: number) => {
    const step = e.key === "ArrowDown" ? 1 : e.key === "ArrowUp" ? -1 : 0;
    if (!step) return;
    e.preventDefault();
    const next = (i + step + choices.length) % choices.length;
    const choice = choices[next];
    if (!choice) return;
    onChange(choice.value);
    refs.current[next]?.focus();
  };
  return (
    <div role="radiogroup" aria-label={label} className="divide-y divide-border rounded-md border border-border">
      {choices.map((c, i) => {
        const selected = c.value === value;
        return (
          <button
            key={c.value}
            ref={(el) => {
              refs.current[i] = el;
            }}
            type="button"
            role="radio"
            aria-checked={selected}
            tabIndex={i === current ? 0 : -1}
            onClick={() => onChange(c.value)}
            onKeyDown={(e) => onKey(e, i)}
            title={c.title}
            className={cn("flex w-full items-center gap-3 px-3 py-2 text-left text-sm", selected ? "bg-accent/10" : "hover:bg-raised")}
          >
            <span aria-hidden className={cn("grid h-4 w-4 shrink-0 place-items-center rounded-full border", selected ? "border-accent bg-accent text-surface" : "border-field")}>
              {selected && <Check size={10} />}
            </span>
            <span className="min-w-0 flex-1">
              <span className="block break-words">{c.label}</span>
              {c.detail && <span className="block break-words text-xs text-muted">{c.detail}</span>}
            </span>
          </button>
        );
      })}
    </div>
  );
}
