// SPDX-License-Identifier: LicenseRef-ABPM
import { AiAssist } from "./AiAssist";
import { useId } from "react";
import { cn } from "@/shared/cn";

/** Pole wielowierszowe z etykietą (zawija tekst — bez poziomego przewijania). */
function TextAreaBase({
  label,
  value,
  onChange,
  rows = 6,
  error,
  placeholder,
  mono,
  className,
}: {
  label: string;
  value: string;
  onChange: (next: string) => void;
  rows?: number;
  error?: string | null;
  placeholder?: string;
  mono?: boolean;
  className?: string;
}) {
  const id = useId();
  const errId = `${id}-err`;
  return (
    <div className={cn("flex flex-col gap-1", className)}>
      <label htmlFor={id} className="text-sm text-muted">
        {label}
      </label>
      <textarea
        id={id}
        rows={rows}
        value={value}
        placeholder={placeholder}
        spellCheck={false}
        onChange={(e) => onChange(e.target.value)}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? errId : undefined}
        className={cn(
          "w-full min-w-0 resize-y whitespace-pre-wrap break-words rounded-md border bg-surface px-2.5 py-1.5 text-sm text-text",
          mono && "font-mono text-xs",
          error ? "border-danger" : "border-field",
        )}
      />
      {error && (
        <p id={errId} className="text-xs text-danger">
          {error}
        </p>
      )}
    </div>
  );
}

/**
 * TextArea: asystent AI w prawym górnym rogu pola. Domyślnie włączony dla tekstu, wyłączony dla pól `mono`
 * (JSON, klucze, certyfikaty: nie wysyłamy ich do AI). `assist` nadpisuje domyślne.
 */
export function TextArea({ assist, className, ...props }: Parameters<typeof TextAreaBase>[0] & { assist?: boolean }) {
  if (!(assist ?? !props.mono)) return <TextAreaBase {...props} className={className} />;
  return (
    <AiAssist className={className} label={props.label} value={props.value} format="plain" onApply={(text) => props.onChange(text)}>
      {() => <TextAreaBase {...props} />}
    </AiAssist>
  );
}
