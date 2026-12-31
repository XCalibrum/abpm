// SPDX-License-Identifier: LicenseRef-ABPM
import { AiAssist } from "./AiAssist";
import { FieldTranslations } from "./FieldTranslations";
import { InfoTip } from "./InfoTip";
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
  info,
  translateRef,
  suggestions,
}: {
  label: string;
  value: string;
  onCommit: (next: string) => void;
  /** wyjaśnienie pola w ikonie (i) przy etykiecie */
  info?: string;
  /** odnośnik pola dla wartości w innych językach (np. `agent:<id>:name`), pokazuje ikonę języków */
  translateRef?: string;
  /** podpowiedzi do pola jednowierszowego, można wpisać też własną wartość */
  suggestions?: string[];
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
      <span className="flex items-center gap-1">
        <label htmlFor={id} className="text-sm text-muted">
          {label}
        </label>
        {info && <InfoTip text={info} label={label} />}
        {translateRef && <FieldTranslations fieldRef={translateRef} label={label} value={value} />}
      </span>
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
          list={suggestions ? `${id}-list` : undefined}
          autoComplete={type === "password" ? "new-password" : undefined}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") commit();
            if (e.key === "Escape") setDraft(value);
          }}
        />
      )}
      {suggestions && (
        <datalist id={`${id}-list`}>
          {suggestions.map((option) => (
            <option key={option} value={option} />
          ))}
        </datalist>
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
