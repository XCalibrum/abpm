// SPDX-License-Identifier: LicenseRef-ABPM
import { forwardRef, useId } from "react";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import { FieldTranslations } from "./FieldTranslations";
import { InfoTip } from "./InfoTip";

export interface InputFieldProps {
  label: string;
  value: string;
  onChange: (next: string) => void;
  type?: "text" | "password" | "url" | "number" | "date" | "datetime-local" | "time";
  error?: string | null;
  placeholder?: string;
  autoComplete?: string;
  required?: boolean;
  className?: string;
  /** atrybuty natywne pól liczby i tekstu (zakres, krok, długość) */
  min?: number | string;
  max?: number | string;
  step?: number | string;
  maxLength?: number;
  /** odnośnik pola dla wartości w innych językach (np. `skill:<id>:name`), pokazuje ikonę języków */
  translateRef?: string;
  /** język, w którym jest wartość pola, gdy to nie język interfejsu */
  translateFrom?: string;
  /** podpowiedź przy etykiecie (ikona informacji zamiast przypisu pod polem) */
  info?: string;
}

/** Pole formularza (kontrolowane) z etykietą i błędem pod polem — do okien i kreatorów. */
export const InputField = forwardRef<HTMLInputElement, InputFieldProps>(function InputField(
  { label, value, onChange, type = "text", error, placeholder, autoComplete, required, className, min, max, step, maxLength, translateRef, translateFrom, info },
  ref,
) {
  const t = useT();
  const id = useId();
  const errId = `${id}-err`;
  return (
    <div className={cn("flex flex-col gap-1", className)}>
      <span className="flex items-center gap-1">
        <label htmlFor={id} className="text-sm text-muted">
          {label}
          {required && <span aria-hidden> *</span>}
        </label>
        {info && <InfoTip text={info} label={`${t("info.more")}: ${label}`} />}
        {translateRef && <FieldTranslations fieldRef={translateRef} label={label} value={value} original={translateFrom} />}
      </span>
      <input
        ref={ref}
        id={id}
        type={type}
        value={value}
        placeholder={placeholder}
        autoComplete={autoComplete ?? (type === "password" ? "new-password" : "off")}
        required={required}
        min={min}
        max={max}
        step={step}
        maxLength={maxLength}
        onChange={(e) => onChange(e.target.value)}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? errId : undefined}
        className={cn("w-full min-w-0 rounded-md border bg-surface px-2.5 py-1.5 text-sm text-text", error ? "border-danger" : "border-field")}
      />
      {error && (
        <p id={errId} className="text-xs text-danger">
          {error}
        </p>
      )}
    </div>
  );
});
