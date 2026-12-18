// SPDX-License-Identifier: LicenseRef-ABPM
import { useId } from "react";
import { cn } from "@/shared/cn";
import { InfoTip } from "./InfoTip";

/** Przełącznik włącz/wyłącz z etykietą (rola `switch`, obsługa klawiatury jak przycisk). */
export function Switch({
  checked,
  onChange,
  label,
  className,
  disabled = false,
  ariaLabel,
  info,
}: {
  checked: boolean;
  onChange: (next: boolean) => void;
  label?: string;
  className?: string;
  disabled?: boolean;
  /** dostępowa nazwa przycisku (gdy nazwa jest osobnym odnośnikiem obok przełącznika) */
  ariaLabel?: string;
  /** objaśnienie pod ikoną (i) obok etykiety */
  info?: string;
}) {
  const id = useId();
  return (
    <span className={cn("flex w-fit items-center gap-2 py-0.5 text-sm", className)}>
      <button
        id={id}
        type="button"
        role="switch"
        aria-checked={checked}
        aria-label={ariaLabel}
        disabled={disabled}
        onClick={() => onChange(!checked)}
        className={cn(
          "relative inline-flex h-5 w-9 shrink-0 items-center rounded-full border transition-colors disabled:cursor-not-allowed disabled:opacity-70",
          checked ? "border-accent bg-accent" : "border-field bg-raised",
        )}
      >
        <span
          aria-hidden
          className={cn("inline-block h-3.5 w-3.5 rounded-full bg-surface shadow transition-transform", checked ? "translate-x-4" : "translate-x-0.5")}
        />
      </button>
      {label && (
        <label htmlFor={id} className={cn("select-none text-muted", disabled ? "cursor-not-allowed" : "cursor-pointer")}>
          {label}
        </label>
      )}
      {info && <InfoTip text={info} label={label} />}
    </span>
  );
}
