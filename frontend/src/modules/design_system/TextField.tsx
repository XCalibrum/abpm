// SPDX-License-Identifier: LicenseRef-ABPM
import { AiAssist } from "./AiAssist";
import { useEffect, useId, useState } from "react";
import { cn } from "@/shared/cn";

/**
 * Pole z etykietą zapisywane po opuszczeniu pola (jednowierszowe także po Enter) — bez osobnego
 * przycisku. `rows` > 1 → pole wielowierszowe. Błąd z serwera pod polem (`aria-describedby`).
 */
function TextFieldBase({
  label,
  value,
  onCommit,
  type = "text",
  rows = 1,
  mono,
  error,
  placeholder,
  className,
}: {
  label: string;
  value: string;
  onCommit: (next: string) => void;
  type?: "text" | "number" | "password";
  rows?: number;
  mono?: boolean;
  error?: string | null;
  placeholder?: string;
  className?: string;
}) {
  const id = useId();
  const errId = `${id}-err`;
  const [draft, setDraft] = useState(value);
  useEffect(() => setDraft(value), [value]);
  const commit = () => {
    if (draft !== value) onCommit(draft);
  };
  const common = {
    id,
    value: draft,
    placeholder,
    onBlur: commit,
    "aria-invalid": error ? true : undefined,
    "aria-describedby": error ? errId : undefined,
    className: cn("w-full min-w-0 rounded-md border bg-surface px-2.5 py-1.5 text-sm text-text", mono && "font-mono text-xs", error ? "border-danger" : "border-field"),
  } as const;
  return (
    <div className={cn("flex flex-col gap-1", className)}>
      <label htmlFor={id} className="text-sm text-muted">
        {label}
      </label>
      {rows > 1 ? (
        <textarea
          {...common}
          rows={rows}
          spellCheck={false}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Escape") setDraft(value);
          }}
          className={cn(common.className, "resize-y whitespace-pre-wrap break-words")}
        />
      ) : (
        <input
          {...common}
          type={type}
          autoComplete={type === "password" ? "new-password" : undefined}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") commit();
            if (e.key === "Escape") setDraft(value);
          }}
        />
      )}
      {error && (
        <p id={errId} className="text-xs text-danger">
          {error}
        </p>
      )}
    </div>
  );
}

/** TextField: opcjonalny asystent AI (`assist`) w prawym górnym rogu pola. */
export function TextField({ assist, ...props }: Parameters<typeof TextFieldBase>[0] & { assist?: boolean }) {
  if (!assist) return <TextFieldBase {...props} />;
  return (
    <AiAssist label={props.label} value={props.value} format="plain" onApply={(text) => props.onCommit(text)}>
      {() => <TextFieldBase {...props} />}
    </AiAssist>
  );
}
