// SPDX-License-Identifier: LicenseRef-ABPM
import { Check, Copy } from "lucide-react";
import { useState } from "react";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import { optionLabel, type FormField, type Tone } from "./formModel";

const TONES: Record<Tone, string> = {
  "": "border-border bg-raised text-text",
  success: "border-success/40 bg-success/10 text-success",
  danger: "border-danger/40 bg-danger/10 text-danger",
  warning: "border-warning/40 bg-warning/10 text-warning",
  info: "border-accent/40 bg-accent/10 text-accent",
};

const isEmpty = (v: unknown) => v === undefined || v === null || v === "" || (Array.isArray(v) && v.length === 0);

/** Etykieta statusu: wartość z danych zamieniona na nazwę i kolor wg opcji pola, nieznana wartość zostaje neutralna. */
export function StatusBadge({ field, value }: { field: FormField; value: unknown }) {
  const option = field.options.find((o) => o.key === String(value));
  return <span className={cn("inline-block rounded-full border px-2.5 py-0.5 text-sm font-medium", TONES[option?.tone ?? ""])}>{optionLabel(field, value)}</span>;
}

/** Kwota: liczba w formacie polskim z walutą z pola (`unit`). */
export function formatAmount(value: unknown, currency?: string): string {
  const num = typeof value === "number" ? value : Number(String(value).replace(",", "."));
  if (!Number.isFinite(num)) return String(value);
  const text = new Intl.NumberFormat("pl-PL", { minimumFractionDigits: Number.isInteger(num) ? 0 : 2, maximumFractionDigits: 2 }).format(num);
  return currency ? `${text} ${currency}` : text;
}

const cell = (v: unknown): string => (v === null || v === undefined ? "—" : typeof v === "object" ? JSON.stringify(v) : String(v));

/** „Dane”: pary klucz i wartość, puste wartości ukryte (bez poziomego przewijania). */
export function DataGrid({ value }: { value: Record<string, unknown> }) {
  const entries = Object.entries(value).filter(([, v]) => !isEmpty(typeof v === "string" ? v.trim() : v));
  if (entries.length === 0) return <span className="text-muted">—</span>;
  return (
    <dl className="grid gap-x-4 gap-y-1 text-sm sm:grid-cols-[minmax(8rem,14rem)_1fr]">
      {entries.map(([k, v]) => (
        <div key={k} className="contents">
          <dt className="break-words text-xs text-muted sm:pt-0.5">{k}</dt>
          <dd className="min-w-0 break-words">{cell(v)}</dd>
        </div>
      ))}
    </dl>
  );
}

/** „JSON”: zwijany podgląd z kopiowaniem. */
export function JsonView({ value, label }: { value: unknown; label: string }) {
  const t = useT();
  const [copied, setCopied] = useState(false);
  const text = JSON.stringify(value, null, 2);
  const copy = () => {
    void navigator.clipboard?.writeText(text).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    });
  };
  return (
    <details className="rounded-md border border-border">
      <summary className="cursor-pointer select-none px-2 py-1 text-sm text-muted">{label}</summary>
      <div className="relative border-t border-border">
        <button type="button" onClick={copy} aria-label={t("form.json.copy")} className="absolute right-1 top-1 grid h-7 w-7 place-items-center rounded-md bg-surface text-muted hover:text-text">
          {copied ? <Check size={14} aria-hidden /> : <Copy size={14} aria-hidden />}
        </button>
        <pre className="max-h-96 overflow-y-auto overflow-x-hidden whitespace-pre-wrap break-all p-2 pr-10 font-mono text-xs">{text}</pre>
      </div>
    </details>
  );
}

/** Wartość pola wyniku (status, kwota, dane, JSON) tylko do odczytu. */
export function ResultValue({ field, value }: { field: FormField; value: unknown }) {
  const t = useT();
  if (isEmpty(value)) return <span className="text-muted">—</span>;
  if (field.type === "status") return <StatusBadge field={field} value={value} />;
  if (field.type === "amount") return <span className="text-sm font-medium tabular-nums">{formatAmount(value, field.unit)}</span>;
  if (field.type === "data" && value && typeof value === "object" && !Array.isArray(value)) return <DataGrid value={value as Record<string, unknown>} />;
  return <JsonView value={value} label={t("form.json.show")} />;
}
