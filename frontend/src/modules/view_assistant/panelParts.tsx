// SPDX-License-Identifier: LicenseRef-ABPM
/** Części panelu czatu na ekranie: potwierdzenie usunięcia, wpisane pola z cofnięciem, odczyty i koszt odpowiedzi. */
import { ChevronDown, ChevronRight, Undo2 } from "lucide-react";
import { useState } from "react";
import { Button } from "@/modules/design_system";
import { useLocale, useT } from "@/shared/i18n";

export interface Confirm {
  id: string;
  op: "delete" | "fill" | "call" | "element";
  /** operacja na pozycjach listy */
  action?: "delete" | "move" | "duplicate";
  folder?: string;
  /** wywołanie systemu: metoda z adresem i treść żądania */
  request?: string;
  details?: string;
  status: "pending" | "done" | "rejected" | "conflict";
  object: string;
  items: string[];
  message: string;
  /** zapis na ekranie, który zapisuje od razu: ekran, pola „było, będzie” i wartości dla kontrolek */
  path?: string;
  fields?: { key: string; label: string; before: unknown; after: unknown }[];
  values?: Record<string, unknown>;
  before?: Record<string, unknown>;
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

function Value({ value }: { value: unknown }) {
  const t = useT();
  const text = typeof value === "boolean" ? t(value ? "view.confirm.on" : "view.confirm.off") : Array.isArray(value) ? value.join(", ") : String(value ?? "");
  if (!text) return <span className="text-muted">{t("view.confirm.empty")}</span>;
  return <span className="whitespace-pre-wrap break-words">{text}</span>;
}

interface ConfirmsProps {
  items: Confirm[];
  /** powód, dla którego kliknięcie nic nie zrobiło (inny ekran, zmienione pole) */
  notes: Record<string, string>;
  busy: boolean;
  onAnswer: (item: Confirm, accept: boolean) => void;
}

export function Confirms({ items, notes, busy, onAnswer }: ConfirmsProps) {
  const t = useT();
  if (!items.length) return null;
  return (
    <div className="max-h-[50%] shrink-0 space-y-2 overflow-y-auto overflow-x-hidden border-t border-border px-3 py-2">
      {items.map((c) => {
        const fill = c.op === "fill";
        const call = c.op === "call";
        const moves = c.action === "move" || c.action === "duplicate" ? c.action : null;
        const title = call
          ? t("view.confirm.call_title")
          : moves
            ? t(`view.confirm.${moves}_title`, { object: c.object, folder: c.folder || t("view.confirm.root") })
            : t(fill ? "view.confirm.save_title" : "view.confirm.title", { object: c.object });
        return (
          <section key={c.id} aria-label={title} className="space-y-1 rounded-md border border-warning/60 bg-warning/10 px-3 py-2 text-sm">
            <p className="break-words font-semibold">{title}</p>
            {call ? (
              <>
                <p className="break-all font-mono text-xs">{c.request}</p>
                {c.details && <pre className="max-h-40 overflow-y-auto overflow-x-hidden whitespace-pre-wrap break-all text-xs">{c.details}</pre>}
              </>
            ) : fill ? (
              <dl className="space-y-1">
                {c.fields?.map((f) => (
                  <div key={f.key}>
                    <dt className="break-words font-medium">{f.label}</dt>
                    <dd className="max-h-20 overflow-y-auto overflow-x-hidden pl-3 text-xs text-muted">
                      {t("view.confirm.before")} <Value value={f.before} />
                    </dd>
                    <dd className="max-h-40 overflow-y-auto overflow-x-hidden pl-3">
                      {t("view.confirm.after")} <Value value={f.after} />
                    </dd>
                  </div>
                ))}
              </dl>
            ) : (
              <ul className="list-disc pl-5">
                {c.items.map((name, i) => (
                  <li key={i} className="break-words">
                    {name}
                  </li>
                ))}
              </ul>
            )}
            {c.status === "conflict" ? (
              <>
                <p role="alert" className="text-xs text-danger">
                  {c.message}
                </p>
                <div className="flex justify-end">
                  <Button variant="ghost" disabled={busy} onClick={() => onAnswer(c, false)}>
                    {t("view.confirm.close")}
                  </Button>
                </div>
              </>
            ) : (
              <>
                <p className="text-xs text-muted">{t(call ? "view.confirm.why_call" : fill ? "view.confirm.why_save" : moves ? "view.confirm.why_element" : "view.confirm.why")}</p>
                {notes[c.id] && (
                  <p role="alert" className="text-xs text-danger">
                    {notes[c.id]}
                  </p>
                )}
                <div className="flex justify-end gap-2">
                  <Button variant="ghost" disabled={busy} onClick={() => onAnswer(c, false)}>
                    {t("view.confirm.no")}
                  </Button>
                  <Button variant="primary" disabled={busy} onClick={() => onAnswer(c, true)}>
                    {t(call ? "view.confirm.run" : fill ? "view.confirm.save" : moves ? `view.confirm.${moves}` : "view.confirm.yes")}
                  </Button>
                </div>
              </>
            )}
          </section>
        );
      })}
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
