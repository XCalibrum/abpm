// SPDX-License-Identifier: LicenseRef-ABPM
/** Części panelu czatu na ekranie: potwierdzenie usunięcia, wpisane pola z cofnięciem, odczyty i koszt odpowiedzi. */
import { ChevronDown, ChevronRight, Undo2 } from "lucide-react";
import { useState } from "react";
import { Button } from "@/modules/design_system";
import { useLocale, useT } from "@/shared/i18n";

export interface Confirm {
  id: string;
  status: "pending" | "done" | "rejected" | "conflict";
  object: string;
  items: string[];
  message: string;
}

export interface Fill {
  id: string;
  labels: string[];
  saves: boolean;
  undo: () => void | Promise<void>;
}

export interface Turn {
  reads: { what: string; name: string; count: number; tokens: number }[];
  input_tokens: number;
  cached_tokens: number;
  output_tokens: number;
}

export function Confirms({ items, onAnswer }: { items: Confirm[]; onAnswer: (id: string, accept: boolean) => void }) {
  const t = useT();
  if (!items.length) return null;
  return (
    <div className="max-h-[40%] shrink-0 space-y-2 overflow-y-auto overflow-x-hidden border-t border-border px-3 py-2">
      {items.map((c) => (
        <section key={c.id} aria-label={t("view.confirm.title", { object: c.object })} className="space-y-1 rounded-md border border-warning/60 bg-warning/10 px-3 py-2 text-sm">
          <p className="font-semibold">{t("view.confirm.title", { object: c.object })}</p>
          <ul className="list-disc pl-5">
            {c.items.map((name, i) => (
              <li key={i} className="break-words">
                {name}
              </li>
            ))}
          </ul>
          {c.status === "conflict" ? (
            <p role="alert" className="text-xs text-danger">
              {c.message}
            </p>
          ) : (
            <>
              <p className="text-xs text-muted">{t("view.confirm.why")}</p>
              <div className="flex justify-end gap-2">
                <Button variant="ghost" onClick={() => onAnswer(c.id, false)}>
                  {t("view.confirm.no")}
                </Button>
                <Button variant="primary" onClick={() => onAnswer(c.id, true)}>
                  {t("view.confirm.yes")}
                </Button>
              </div>
            </>
          )}
        </section>
      ))}
    </div>
  );
}

export function Fills({ items, onUndo }: { items: Fill[]; onUndo: (fill: Fill) => void }) {
  const t = useT();
  if (!items.length) return null;
  return (
    <ul className="max-h-[30%] shrink-0 divide-y divide-border overflow-y-auto overflow-x-hidden border-t border-border px-3 py-1">
      {items.map((f) => {
        const names = f.labels.join(", ");
        return (
          <li key={f.id} className="flex items-start gap-2 py-1.5 text-sm">
            <div className="min-w-0 flex-1 break-words">
              <p className="text-xs text-muted">{t(f.saves ? "view.filled.saved" : "view.filled.draft")}</p>
              <p>{names}</p>
            </div>
            <Button variant="ghost" aria-label={t("view.filled.undo", { name: names })} onClick={() => onUndo(f)}>
              <Undo2 size={14} aria-hidden />
              {t("view.undo")}
            </Button>
          </li>
        );
      })}
    </ul>
  );
}

/** Pod odpowiedzią: co agent przeczytał (rozwijane) i ile tokenów poszło na tę wiadomość. */
export function TurnReads({ turn }: { turn: Turn | undefined }) {
  const t = useT();
  const locale = useLocale();
  const [open, setOpen] = useState(false);
  if (!turn) return null;
  const n = (v: number) => v.toLocaleString(locale);
  const read = turn.reads.reduce((sum, r) => sum + r.tokens, 0);
  return (
    <div className="text-xs text-muted">
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className="flex items-start gap-1 text-left">
        {open ? <ChevronDown size={14} aria-hidden className="shrink-0" /> : <ChevronRight size={14} aria-hidden className="shrink-0" />}
        <span>{t("view.read.title", { tokens: n(read), input: n(turn.input_tokens), output: n(turn.output_tokens) })}</span>
      </button>
      {open && (
        <div className="space-y-1 pl-5 pt-1">
          <ul className="space-y-0.5">
            {turn.reads.map((r, i) => (
              <li key={i} className="break-words">
                {t(`view.read.${r.what}`, { name: r.name, count: r.count })} <span className="whitespace-nowrap">({t("view.read.tokens", { tokens: n(r.tokens) })})</span>
              </li>
            ))}
          </ul>
          {turn.cached_tokens > 0 && <p>{t("view.read.cached", { cached: n(turn.cached_tokens) })}</p>}
          <p>{t("view.read.note")}</p>
        </div>
      )}
    </div>
  );
}
