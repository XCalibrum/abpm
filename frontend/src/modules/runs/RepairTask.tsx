// SPDX-License-Identifier: LicenseRef-ABPM
import { Check, Play, Undo2, X } from "lucide-react";
import { useState } from "react";
import { Button, FormErrorSummary, TextArea } from "@/modules/design_system";
import { FormFill, toPayload, withPrefill, type Values } from "@/modules/forms";
import { api, ApiError, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { Markdown } from "@/shared/markdown";
import { useKept, type Kept } from "./keep";
import type { CompleteBody, HumanTask } from "./runsApi";

/** Poniżej tej pewności wartość jest oznaczona do sprawdzenia (zgodnie z asystentem napraw). */
export const WARN_BELOW = 80;

interface FieldMeta {
  path?: string;
  confidence?: number;
  reason?: string;
}
interface Change {
  title: string;
  before: string;
  after: string;
}
export interface RepairMeta {
  case: string;
  kind: "start" | "step";
  confidence?: number;
  ai?: boolean;
  fields?: Record<string, FieldMeta>;
  tables?: Record<string, number>;
  warnings?: string[];
  events?: number;
  step?: string;
  error?: string;
  process_id?: string;
  changes?: Change[];
  modes?: ("run" | "continue" | "apply" | "agent")[];
}

export function repairMeta(task: HumanTask): RepairMeta | null {
  return (task.prefill?.["$repair"] as RepairMeta | undefined) ?? null;
}

export function isRepair(task: HumanTask): boolean {
  return task.kind === "repair" || task.kind === "repair_process";
}

function Confidence({ value }: { value: number }) {
  const t = useT();
  const low = value < WARN_BELOW;
  return (
    <span className={low ? "font-medium text-danger" : "text-muted"} title={t("repair.confidence_hint")}>
      {t("repair.confidence", { value })}
    </span>
  );
}

/** Zadanie asystenta napraw: wznowienie z zaproponowanymi danymi albo zmiana procesu. */
export function RepairTask({ task, onDone, kept }: { task: HumanTask; onDone: () => void; kept?: Kept }) {
  const t = useT();
  const meta = repairMeta(task);
  const form = task.form;
  const [values, setValues] = useKept<Values>(kept, `${task.id}:values`, () => (form ? withPrefill(form, task.prefill) : {}));
  const [reason, setReason] = useKept(kept, `${task.id}:reason`, () => "");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [messages, setMessages] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);

  const send = async (body: CompleteBody) => {
    setBusy(true);
    setErrors({});
    setMessages([]);
    try {
      await api(`/tasks/${task.id}/complete`, { method: "POST", body });
      onDone();
    } catch (e) {
      if (e instanceof ApiError && e.issues.length) {
        const byField: Record<string, string> = {};
        const rest: string[] = [];
        for (const i of e.issues) {
          const field = (i.params as { field?: string } | undefined)?.field;
          if (field) byField[field] = i.message.replace(/^[^:]+:\s*/, "");
          else rest.push(i.message);
        }
        setErrors(byField);
        setMessages(rest);
      } else setMessages([humanMessage(e)]);
    } finally {
      setBusy(false);
    }
  };

  if (task.kind === "repair_process") {
    const modes = meta?.modes ?? ["apply"];
    return (
      <div className="space-y-4">
        {task.body && <Markdown text={task.body} />}
        <ul aria-label={t("repair.changes")} className="space-y-2">
          {(meta?.changes ?? []).map((c, i) => (
            <li key={i} className="rounded-md border border-border bg-raised p-2 text-sm">
              <div className="font-medium">{c.title}</div>
              <div className="text-xs text-muted">{t("repair.was", { value: c.before || t("repair.empty") })}</div>
              <div className="text-xs">{t("repair.will_be", { value: c.after })}</div>
            </li>
          ))}
        </ul>
        <FormErrorSummary messages={messages} />
        <div className="flex flex-wrap gap-2">
          {modes.includes("run") && (
            <Button variant="primary" busy={busy} onClick={() => void send({ decision: "approve", values: { mode: "run" } })}>
              <Play size={14} aria-hidden />
              {t("repair.apply_run")}
            </Button>
          )}
          {modes.includes("continue") && (
            <Button variant="primary" busy={busy} onClick={() => void send({ decision: "approve", values: { mode: "continue" } })}>
              <Play size={14} aria-hidden />
              {t("repair.apply_continue")}
            </Button>
          )}
          {modes.includes("agent") && (
            <Button variant="primary" busy={busy} onClick={() => void send({ decision: "approve", values: { mode: "agent" } })}>
              <Play size={14} aria-hidden />
              {t("repair.apply_agent")}
            </Button>
          )}
          {modes.includes("apply") && (
            <Button variant="primary" busy={busy} onClick={() => void send({ decision: "approve", values: { mode: "apply" } })}>
              <Check size={14} aria-hidden />
              {t("repair.apply_only")}
            </Button>
          )}
          <Button busy={busy} onClick={() => void send({ decision: "reject" })}>
            <X size={14} aria-hidden />
            {t("repair.reject_change")}
          </Button>
        </div>
      </div>
    );
  }

  const fieldMeta = meta?.fields ?? {};
  const rows = (form?.sections ?? []).flatMap((s) => s.fields.filter((f) => f.key));
  const start = meta?.kind === "start";
  const empty = rows.length === 0 && Object.keys(meta?.tables ?? {}).length === 0;
  return (
    <div className="space-y-4">
      {task.body && <Markdown text={task.body} />}
      {meta?.ai && typeof meta.confidence === "number" && (
        <p className="text-sm">
          <Confidence value={meta.confidence} />
        </p>
      )}
      {(meta?.warnings ?? []).length > 0 && (
        <ul aria-label={t("repair.warnings")} className="list-disc space-y-0.5 pl-5 text-sm text-danger">
          {meta?.warnings?.map((w) => (
            <li key={w}>{w}</li>
          ))}
        </ul>
      )}
      {rows.some((f) => fieldMeta[f.key]) && (
        <ul aria-label={t("repair.sources")} className="space-y-1 text-xs text-muted">
          {rows
            .filter((f) => fieldMeta[f.key])
            .map((f) => {
              const m = fieldMeta[f.key];
              return (
                <li key={f.key}>
                  <span className="font-medium text-text">{f.label || f.key}</span>
                  {m?.path ? ` ${t("repair.from_field", { path: m.path })}` : ""}
                  {typeof m?.confidence === "number" && (
                    <>
                      {" · "}
                      <Confidence value={m.confidence} />
                    </>
                  )}
                  {m?.reason ? ` · ${m.reason}` : ""}
                </li>
              );
            })}
        </ul>
      )}
      {Object.entries(meta?.tables ?? {}).map(([key, count]) => (
        <p key={key} className="text-xs text-muted">
          {t("repair.table_rows", { name: key, count })}
        </p>
      ))}
      {form && rows.length > 0 && (
        <FormFill form={form} translateScope={meta?.kind === "start" && meta.process_id ? `process:${meta.process_id}:in` : undefined} values={values} onChange={setValues} errors={errors} label={t("task.form")} undecided={task.undecided ?? []} decisionLabel={t("repair.needs_check")} />
      )}
      <TextArea label={t("repair.reject_reason")} value={reason} onChange={setReason} rows={2} />
      <FormErrorSummary messages={messages} />
      <div className="flex flex-wrap gap-2">
        <Button variant="primary" busy={busy} onClick={() => void send({ decision: "approve", values: form ? toPayload(form, values) : {} })}>
          {empty ? <Undo2 size={14} aria-hidden /> : <Play size={14} aria-hidden />}
          {t(start ? "repair.resume_start" : empty ? "repair.resume_plain" : "repair.resume")}
        </Button>
        <Button busy={busy} onClick={() => void send({ decision: "reject", text: reason })}>
          <X size={14} aria-hidden />
          {t(start ? "repair.reject_event" : "repair.reject_run")}
        </Button>
      </div>
    </div>
  );
}
