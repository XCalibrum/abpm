// SPDX-License-Identifier: LicenseRef-ABPM
import { ArrowRight, Check, SkipForward, X } from "lucide-react";
import { useState } from "react";
import { Button, ConfirmDialog, FormErrorSummary, TextArea } from "@/modules/design_system";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import { Markdown } from "@/shared/markdown";
import type { CompleteBody, HumanTask } from "./runsApi";

export interface Correction {
  id: string;
  step_title: string;
  label: string;
  before: unknown;
  after: unknown;
  reason?: string;
}
interface Report {
  summary?: string;
  remarks?: string[];
  corrections?: Correction[];
  effects?: string[];
}

const PAGE = 20;

/**
 * Zadanie z punktu kontrolnego: ocena agenta i poprawki „było, będzie” do przyjęcia (wszystkie albo wybrane),
 * dalej bez zmian albo odrzucenie całego procesu z powodem.
 */
export function CheckpointTask({ task, busy, errors, messages, text, onText, onSend }: { task: HumanTask; busy: boolean; errors: Record<string, string>; messages: string[]; text: string; onText: (text: string) => void; onSend: (body: CompleteBody) => void }) {
  const t = useT();
  const report = (task.prefill?.$checkpoint ?? {}) as Report;
  const corrections = report.corrections ?? [];
  const [skipped, setSkipped] = useState<ReadonlySet<string>>(new Set());
  const [page, setPage] = useState(0);
  const [confirm, setConfirm] = useState(false);
  const [missing, setMissing] = useState(false);
  const accepted = corrections.filter((c) => !skipped.has(c.id)).map((c) => c.id);
  const pages = Math.ceil(corrections.length / PAGE);
  const value = (v: unknown) => (v === null || v === undefined || v === "" ? t("checkpoint.task.empty") : typeof v === "string" ? v : JSON.stringify(v));
  const toggle = (id: string, on: boolean) => {
    const next = new Set(skipped);
    if (on) next.delete(id);
    else next.add(id);
    setSkipped(next);
  };
  const reject = () => {
    if (!text.trim()) return setMissing(true);
    setConfirm(true);
  };

  return (
    <div className="space-y-4">
      {report.summary && (
        <section aria-label={t("checkpoint.task.summary")}>
          <Markdown text={report.summary} />
        </section>
      )}
      {!!report.remarks?.length && (
        <section aria-label={t("checkpoint.task.remarks")} className="space-y-1">
          <h4 className="text-sm font-semibold">{t("checkpoint.task.remarks")}</h4>
          <ul className="list-disc space-y-1 pl-5 text-sm">
            {report.remarks.map((r, i) => (
              <li key={i} className="break-words">
                {r}
              </li>
            ))}
          </ul>
        </section>
      )}
      {corrections.length > 0 && (
        <section aria-label={t("checkpoint.task.corrections")} className="space-y-2">
          <h4 className="text-sm font-semibold">{t("checkpoint.task.corrections")}</h4>
          <ul className="space-y-2">
            {corrections.slice(page * PAGE, (page + 1) * PAGE).map((c) => {
              const on = !skipped.has(c.id);
              const name = `${c.step_title}, ${c.label}`;
              return (
                <li key={c.id} className={cn("rounded-lg border p-3", on ? "border-accent/60 bg-accent/5" : "border-border")}>
                  <label className="flex cursor-pointer items-start gap-2">
                    <input type="checkbox" checked={on} onChange={(e) => toggle(c.id, e.target.checked)} aria-label={t("checkpoint.task.pick", { name })} className="mt-1 h-4 w-4 shrink-0 accent-[rgb(var(--accent))]" />
                    <span className="min-w-0 flex-1 space-y-1">
                      <span className="block break-words text-sm font-medium">{name}</span>
                      <span className="flex flex-col gap-1 text-sm sm:flex-row sm:flex-wrap sm:items-center sm:gap-2">
                        <span className="break-all">
                          <span className="text-xs text-muted">{t("checkpoint.task.before")} </span>
                          <span className={cn("rounded bg-danger/10 px-1.5", on && "line-through")}>{value(c.before)}</span>
                        </span>
                        <ArrowRight size={14} aria-hidden className="hidden shrink-0 text-muted sm:block" />
                        <span className="break-all">
                          <span className="text-xs text-muted">{t("checkpoint.task.after")} </span>
                          <span className="rounded bg-success/10 px-1.5 font-medium">{value(c.after)}</span>
                        </span>
                      </span>
                      {c.reason && <span className="block break-words text-xs text-muted">{c.reason}</span>}
                    </span>
                  </label>
                </li>
              );
            })}
          </ul>
          {pages > 1 && (
            <div className="flex items-center justify-between text-xs text-muted">
              <button type="button" className="link disabled:opacity-40" disabled={page === 0} onClick={() => setPage(page - 1)}>
                {t("run.player.page_prev")}
              </button>
              <span>{t("run.player.page", { n: page + 1, total: pages })}</span>
              <button type="button" className="link disabled:opacity-40" disabled={page >= pages - 1} onClick={() => setPage(page + 1)}>
                {t("run.player.page_next")}
              </button>
            </div>
          )}
        </section>
      )}
      {!!report.effects?.length && (
        <section aria-label={t("checkpoint.task.effects")} className="rounded-lg border border-warning/40 bg-warning/10 p-3 text-sm">
          <h4 className="font-semibold">{t("checkpoint.task.effects")}</h4>
          <ul className="list-disc pl-5">
            {report.effects.map((e) => (
              <li key={e} className="break-words">
                {e}
              </li>
            ))}
          </ul>
        </section>
      )}
      <TextArea
        label={t("checkpoint.task.reason")}
        value={text}
        onChange={(v) => {
          setMissing(false);
          onText(v);
        }}
        rows={2}
        error={missing ? t("checkpoint.task.reason_required") : errors.text}
      />
      <FormErrorSummary messages={messages} />
      <div className="flex flex-wrap gap-2">
        {corrections.length > 0 && (
          <Button variant="primary" busy={busy} disabled={accepted.length === 0} onClick={() => onSend({ decision: "approve", text, values: { accept: accepted } })}>
            <Check size={14} aria-hidden />
            {accepted.length === corrections.length ? t("checkpoint.task.accept_all") : t("checkpoint.task.accept_some", { count: accepted.length })}
          </Button>
        )}
        <Button variant={corrections.length > 0 ? "secondary" : "primary"} busy={busy} onClick={() => onSend({ decision: "approve", text, values: { accept: [] } })}>
          <SkipForward size={14} aria-hidden />
          {t("checkpoint.task.continue")}
        </Button>
        <Button busy={busy} onClick={reject}>
          <X size={14} aria-hidden />
          {t("checkpoint.task.reject")}
        </Button>
      </div>
      <ConfirmDialog
        open={confirm}
        onOpenChange={setConfirm}
        title={t("checkpoint.task.reject_title")}
        message={t("checkpoint.task.reject_confirm")}
        confirmLabel={t("checkpoint.task.reject")}
        onConfirm={() => {
          setConfirm(false);
          onSend({ decision: "reject", text });
        }}
      />
    </div>
  );
}
