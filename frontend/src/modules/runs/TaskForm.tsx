// SPDX-License-Identifier: LicenseRef-ABPM
import { Check, X } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Button, FormErrorSummary, TextArea } from "@/modules/design_system";
import { TemplateBar } from "@/modules/form_library";
import { useTaskScope } from "./taskScope";
import { FormFill, toPayload, withPrefill, type Values } from "@/modules/forms";
import { useAccess } from "@/modules/shell";
import { api, ApiError, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { Markdown } from "@/shared/markdown";
import { CheckpointTask } from "./CheckpointTask";
import { ClaimBar } from "./ClaimBar";
import { changedOnly, initialEdits, ObjectFormTask, type ObjectEdits, type ObjectFormPayload } from "./ObjectFormTask";
import { useKept, type Kept } from "./keep";
import { isRepair, RepairTask } from "./RepairTask";
import { TaskAssistant, useTaskDraft } from "./TaskAssistant";
import type { CompleteBody, HumanTask } from "./runsApi";

/**
 * Odpowiedź człowieka na zadanie procesu: pytanie agenta (tekst), akceptacja wyniku (zaakceptuj / odrzuć z uwagami)
 * albo zadanie manualne (formularz). Po sukcesie woła `onDone` — widok odświeża się i pokazuje dalszy ciąg.
 */
export function TaskForm({ task, onDone, kept, slot }: { task: HumanTask; onDone: () => void; kept?: Kept; /** nagłówek karty na ikony zadania (agent, „Biorę to”) */ slot?: HTMLElement | null }) {
  const [typed, setTyped] = useState<string | null>(null);
  return (
    // nie `onInputCapture`: przerysowanie przed `onChange` pola cofnęłoby pierwszy wpis (np. wklejony tekst)
    <div className="space-y-3" onInput={() => setTyped(task.id)}>
      <ClaimBar taskId={task.id} typing={typed === task.id} slot={slot} />
      {task.can_decide === false ? <WatchOnly task={task} /> : isRepair(task) ? <RepairTask task={task} onDone={onDone} kept={kept} /> : <PlainTaskForm task={task} onDone={onDone} kept={kept} slot={slot} />}
    </div>
  );
}

/** Zadanie z osobami wskazanymi w kroku oglądane przez kogoś spoza nich: treść bez formularza decyzji. */
function WatchOnly({ task }: { task: HumanTask }) {
  const t = useT();
  return (
    <div className="space-y-3">
      {task.body && <Markdown text={task.body} />}
      <p className="text-sm text-muted">{t("task.assignees_only")}</p>
    </div>
  );
}

function PlainTaskForm({ task, onDone, kept, slot }: { task: HumanTask; onDone: () => void; kept?: Kept; slot?: HTMLElement | null }) {
  const t = useT();
  const scope = useTaskScope(task);
  const [text, setText] = useKept(kept, `${task.id}:text`, () => "");
  const elements = (task.form?.sections ?? []).flatMap((s) => s.fields).filter((f) => f.type === "object");
  const payloadOf = (key: string) => task.prefill?.[key] as ObjectFormPayload | undefined;
  const [values, setValues] = useKept<Values>(kept, `${task.id}:values`, () => (task.form ? { ...withPrefill(task.form, task.prefill), ...(task.draft?.values as Values | undefined) } : {}));
  const [edits, setEdits] = useKept<Record<string, ObjectEdits>>(kept, `${task.id}:edits`, () =>
    Object.fromEntries(
      elements.flatMap((f) => {
        const payload = payloadOf(f.key);
        if (!payload) return [];
        const drafted = task.draft?.records?.[f.key] ?? {};
        const rows = initialEdits(payload);
        return [[f.key, Object.fromEntries(Object.entries(rows).map(([id, row]) => [id, { ...row, ...(drafted[id] as Values | undefined) }]))]];
      }),
    ),
  );
  const draft = useTaskDraft(task, setValues, setEdits);
  const { allows } = useAccess();
  const objectChanges = () =>
    Object.fromEntries(
      elements.flatMap((f) => {
        const payload = payloadOf(f.key);
        return payload ? [[f.key, changedOnly(payload, edits[f.key] ?? {})]] : [];
      }),
    );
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

  if (task.kind === "checkpoint") {
    return <CheckpointTask key={task.id} task={task} busy={busy} errors={errors} messages={messages} text={text} onText={setText} onSend={(body) => void send(body)} />;
  }

  if (task.kind === "review" && task.form) {
    const form = task.form;
    const canReject = task.allow_reject !== false;
    const locked = new Set((form.sections ?? []).flatMap((s) => s.fields.filter((f) => f.editable === false).map((f) => f.key)));
    return (
      <div className="space-y-4">
        {task.body && <Markdown text={task.body} />}
        <TaskAssistant key={task.id} draft={draft} slot={slot} />
        <FormFill form={form} translateScope={scope} values={values} onChange={setValues} errors={errors} label={t("task.form")} readOnly={!!form.read_only} lockedKeys={locked} undecided={task.undecided ?? []} decisionLabel={t("form.needs_decision")} />
        {canReject && <TextArea label={t("task.reject_notes")} value={text} onChange={setText} rows={2} error={errors.text} />}
        <FormErrorSummary messages={messages} />
        <div className="flex flex-wrap gap-2">
          <Button variant="primary" busy={busy} onClick={() => void send({ decision: "approve", values: toPayload(form, values) })}>
            <Check size={14} aria-hidden />
            {t(canReject ? "task.accept_data" : "task.next")}
          </Button>
          {canReject && (
            <Button busy={busy} onClick={() => void send({ decision: "reject", text, values: toPayload(form, values) })}>
              <X size={14} aria-hidden />
              {t("task.reject_data")}
            </Button>
          )}
        </div>
      </div>
    );
  }

  if (task.kind === "manual" && task.form) {
    const manualForm = task.form;
    const fill = (tools: ReactNode) => (
      <FormFill
        form={manualForm}
        tools={tools}
        translateScope={scope}
        values={values}
        onChange={(v) => {
          draft.saveValues(values, v);
          setValues(v);
        }}
        errors={errors}
        label={t("task.form")}
        renderObject={(f) => {
          const payload = payloadOf(f.key);
          return payload ? <ObjectFormTask payload={payload} title={f.label} edits={edits[f.key] ?? {}} onChange={(v) => {
            draft.saveRecords(f.key, edits[f.key] ?? {}, v);
            setEdits({ ...edits, [f.key]: v });
          }} /> : null;
        }}
      />
    );
    return (
      <form
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          void send({ values: { ...toPayload(manualForm, values), ...objectChanges() } });
        }}
        className="space-y-4"
      >
        {task.body && <Markdown text={task.body} />}
        <TaskAssistant key={task.id} draft={draft} slot={slot} />
        {allows("form.use") ? (
          <TemplateBar
            form={manualForm}
            values={values}
            onApply={(next) => {
              draft.saveValues(values, next);
              setValues(next);
            }}
          >
            {fill}
          </TemplateBar>
        ) : (
          fill(null)
        )}
        <FormErrorSummary messages={messages} />
        <Button type="submit" variant="primary" busy={busy}>
          <Check size={14} aria-hidden />
          {t("task.send")}
        </Button>
      </form>
    );
  }

  if (task.kind === "ack") {
    return (
      <div className="space-y-3">
        <Markdown text={task.body} />
        <TaskAssistant key={task.id} draft={draft} slot={slot} />
        <FormErrorSummary messages={messages} />
        <Button variant="primary" busy={busy} onClick={() => void send({ decision: "approve" })}>
          <Check size={14} aria-hidden />
          {t("task.ack_done")}
        </Button>
      </div>
    );
  }

  if (task.kind === "approval") {
    return (
      <div className="space-y-3">
        <Markdown text={task.body} />
        <TextArea label={task.final ? t("task.notes_optional") : t("task.notes")} value={text} onChange={setText} rows={3} error={errors.text} />
        <FormErrorSummary messages={messages} />
        <div className="flex flex-wrap gap-2">
          <Button variant="primary" busy={busy} onClick={() => void send({ decision: "approve", text })}>
            <Check size={14} aria-hidden />
            {task.deletion ? t("task.delete") : task.final ? t("task.accept_last") : t("task.accept")}
          </Button>
          <Button busy={busy} onClick={() => void send({ decision: "reject", text })}>
            <X size={14} aria-hidden />
            {task.deletion ? t("task.delete_cancel") : task.final ? t("task.stop") : t("task.reject")}
          </Button>
        </div>
      </div>
    );
  }

  return (
    <form
      noValidate
      onSubmit={(e) => {
        e.preventDefault();
        void send({ text });
      }}
      className="space-y-3"
    >
      <Markdown text={task.body} />
      <TextArea label={t("task.answer")} value={text} onChange={setText} rows={3} />
      <FormErrorSummary messages={messages} />
      <Button type="submit" variant="primary" busy={busy}>
        {t("task.reply")}
      </Button>
    </form>
  );
}
