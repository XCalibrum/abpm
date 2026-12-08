// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useState, type ReactNode } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { PenLine, Search, Workflow, Zap } from "lucide-react";
import {
  Alert,
  Button,
  ChoiceField,
  ChoiceList,
  FormPage,
  InputField,
  Modal,
  Segmented,
  TextArea,
  IconField,
  TileIcon,
} from "@/modules/design_system";
import {
  allFields,
  cleanForm,
  FormBuilder,
  formOf,
  type Form,
  type FormField,
} from "@/modules/forms";
import { api } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { EventFieldPicker } from "./EventFieldPicker";
import {
  TRIGGER_KINDS,
  triggerOf,
  type ErrorHandling,
  type ProcessDetail,
  type ProcessSpec,
  type TriggerKind,
} from "./processApi";
import { TRIGGER_ICONS } from "./triggerIcons";
import { useProcess } from "./useProcess";

/** Podwidok procesu z formularzem zapisującym całą definicję; po zapisie wraca do kanwy. */
function ProcessForm({
  title,
  build,
  children,
  showAudit,
}: {
  title: string;
  showAudit?: boolean;
  build: (p: ProcessDetail) => ((spec: ProcessSpec) => ProcessSpec) | null;
  children: (p: ProcessDetail) => ReactNode;
}) {
  const t = useT();
  const navigate = useNavigate();
  const { processId = "" } = useParams();
  const { process, error, saveErrors, save } = useProcess(processId);
  const [busy, setBusy] = useState(false);
  if (!process) return error ? <Alert>{error}</Alert> : null;
  const base = `/processes/${process.id}`;
  const submit = async () => {
    const change = build(process);
    if (!change) {
      navigate(base, { replace: true });
      return;
    }
    setBusy(true);
    const saved = await save(change(process.spec));
    setBusy(false);
    if (saved) navigate(base, { replace: true });
  };
  return (
    <FormPage
      title={title}
      crumbs={[
        { label: t("nav.processes"), to: "/processes" },
        { label: process.name, to: base },
      ]}
      cancelTo={base}
      onSubmit={submit}
      busy={busy}
      errors={saveErrors}
      audit={showAudit ? process : undefined}
    >
      {children(process)}
    </FormPage>
  );
}

type Properties = {
  name: string;
  description: string;
  error_handling: ErrorHandling;
  error_process_id: string | null;
};

/** Obsługa błędów procesu: domyślna z Ustawień (z nazwą), własny proces albo brak. */
function ErrorHandlingField({
  process,
  value,
  onChange,
}: {
  process: ProcessDetail;
  value: Properties;
  onChange: (patch: Partial<Properties>) => void;
}) {
  const t = useT();
  const [processes, setProcesses] = useState<{ id: string; name: string }[]>(
    [],
  );
  const [fallback, setFallback] = useState<string | null>(null);
  useEffect(() => {
    api<{ items: { id: string; name: string }[] }>("/processes").then(
      (r) => setProcesses(r.items),
      () => setProcesses([]),
    );
    api<{ items: { key: string; value: unknown }[] }>("/settings").then(
      (r) =>
        setFallback(
          String(
            r.items.find((i) => i.key === "processes.default_error_process_id")
              ?.value ?? "",
          ),
        ),
      () => setFallback(null),
    );
  }, []);
  const defaultName = fallback
    ? processes.find((p) => p.id === fallback)?.name
    : null;
  const others = processes.filter((p) => p.id !== process.id);
  return (
    <fieldset className="space-y-2">
      <legend className="mb-1 text-sm text-muted">
        {t("process.error_handling")}
      </legend>
      <ChoiceList
        label={t("process.error_handling")}
        value={value.error_handling}
        onChange={(v) => onChange({ error_handling: v as ErrorHandling })}
        choices={[
          {
            value: "default",
            label: defaultName
              ? t("process.error_handling.default_named", { name: defaultName })
              : fallback === ""
                ? t("process.error_handling.default_empty")
                : t("process.error_handling.default"),
          },
          { value: "process", label: t("process.error_handling.process") },
          { value: "none", label: t("process.error_handling.none") },
        ]}
      />
      {value.error_handling === "process" && (
        <ChoiceField
          label={t("process.error_handling.pick")}
          value={value.error_process_id}
          onChange={(id) => onChange({ error_process_id: id })}
          choices={others.map((p) => ({ value: p.id, label: p.name }))}
        />
      )}
    </fieldset>
  );
}

function PropertiesFields({
  process,
  onChange,
}: {
  process: ProcessDetail;
  onChange: (v: Properties) => void;
}) {
  const t = useT();
  const [draft, setDraft] = useState<Properties>({
    name: process.spec.name,
    description: process.spec.description,
    error_handling: process.spec.error_handling ?? "default",
    error_process_id: process.spec.error_process_id ?? null,
  });
  const set = (patch: Partial<Properties>) => {
    const next = { ...draft, ...patch };
    setDraft(next);
    onChange(next);
  };
  return (
    <>
      <InputField
        label={t("process.name")}
        value={draft.name}
        required
        onChange={(name) => set({ name })}
      />
      <IconField
        owner={{ kind: "process", id: process.id }}
        fallback={<TileIcon icon={Workflow} />}
      />
      <TextArea
        label={t("process.description")}
        value={draft.description}
        rows={4}
        onChange={(description) => set({ description })}
      />
      <ErrorHandlingField process={process} value={draft} onChange={set} />
    </>
  );
}

/** Właściwości procesu `/processes/:processId/properties` (ikona ołówka na kanwie). */
export function ProcessPropertiesPage() {
  const t = useT();
  const [draft, setDraft] = useState<Properties | null>(null);
  return (
    <ProcessForm
      title={t("process.edit")}
      showAudit
      build={() =>
        draft
          ? (spec) => ({
              ...spec,
              ...draft,
              name: draft.name.trim(),
              error_process_id:
                draft.error_handling === "process"
                  ? draft.error_process_id
                  : null,
            })
          : null
      }
    >
      {(p) => <PropertiesFields process={p} onChange={setDraft} />}
    </ProcessForm>
  );
}

/** Zdarzenia publikowane przez skonfigurowane usługi wyzwalające: kilka w miejscu, więcej w oknie z szukaniem. */
function KnownEvents({
  current,
  onPick,
}: {
  current: string;
  onPick: (name: string) => void;
}) {
  const t = useT();
  const [services, setServices] = useState<
    { id: string; name: string; event_name: string }[]
  >([]);
  useEffect(() => {
    api<{ items: { id: string; name: string; event_name: string }[] }>(
      "/trigger-services",
    ).then(
      (r) => setServices(r.items),
      () => setServices([]),
    );
  }, []);
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  if (services.length === 0) return null;
  if (services.length <= EVENTS_INLINE)
    return (
      <div className="flex flex-wrap items-center gap-1.5 text-xs">
        <span className="text-muted">{t("process.trigger.known_events")}</span>
        {services.map((s) => (
          <button
            key={s.id}
            type="button"
            aria-pressed={current === s.event_name}
            onClick={() => onPick(s.event_name)}
            className="rounded-full border border-field px-2.5 py-0.5 text-muted hover:border-accent hover:text-accent aria-pressed:border-accent aria-pressed:bg-accent/10 aria-pressed:text-accent"
          >
            {s.name}
            <span className="text-muted"> · </span>
            {s.event_name}
          </button>
        ))}
      </div>
    );
  const needle = q.trim().toLowerCase();
  const shown = needle
    ? services.filter((s) =>
        `${s.name} ${s.event_name}`.toLowerCase().includes(needle),
      )
    : services;
  return (
    <>
      <Button
        onClick={() => {
          setQ("");
          setOpen(true);
        }}
      >
        <Search size={14} aria-hidden />
        {t("process.trigger.pick_event")}
      </Button>
      <Modal
        open={open}
        onOpenChange={setOpen}
        title={t("process.trigger.pick_event")}
      >
        <div className="space-y-3">
          <label className="flex items-center gap-2 rounded-md border border-border px-2 py-1.5">
            <Search size={14} aria-hidden className="text-muted" />
            <input
              aria-label={t("picker.search")}
              placeholder={t("picker.search")}
              value={q}
              onChange={(e) => setQ(e.target.value)}
              className="min-w-0 flex-1 bg-transparent text-sm outline-none"
            />
          </label>
          {shown.length === 0 ? (
            <p className="py-1 text-sm text-muted">{t("picker.no_results")}</p>
          ) : (
            <ul
              aria-label={t("process.trigger.known_events")}
              className="max-h-[60vh] space-y-0.5 overflow-y-auto overflow-x-hidden"
            >
              {shown.map((s) => (
                <li key={s.id}>
                  <button
                    type="button"
                    aria-pressed={current === s.event_name}
                    onClick={() => {
                      onPick(s.event_name);
                      setOpen(false);
                    }}
                    className="flex w-full flex-col rounded-md px-2 py-1.5 text-left text-sm hover:bg-raised aria-pressed:bg-accent/10 aria-pressed:text-accent"
                  >
                    <span>{s.event_name}</span>
                    <span className="text-xs text-muted">{s.name}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      </Modal>
    </>
  );
}

/** Do tylu zdarzeń wybór w miejscu, powyżej okno z szukaniem. */
const EVENTS_INLINE = 6;

type Trigger = ReturnType<typeof triggerOf>;

function TriggerFields({
  process,
  form,
  onChange,
  onForm,
}: {
  process: ProcessDetail;
  form: Form;
  onChange: (trigger: Trigger) => void;
  onForm: (f: Form) => void;
}) {
  const t = useT();
  const [trigger, setTrigger] = useState(triggerOf(process.spec));
  const [pickFor, setPickFor] = useState<string | null>(null);
  const [pickColumn, setPickColumn] = useState<{
    key: string;
    column: string;
  } | null>(null);
  const set = (patch: Partial<typeof trigger>) => {
    const next = { ...trigger, ...patch };
    setTrigger(next);
    onChange(next);
  };
  const fields = allFields(form);
  const pickField = pickFor ? fields.find((f) => f.key === pickFor) : undefined;
  const pickValue =
    pickFor && trigger.params?.[pickFor]
      ? String((trigger.params[pickFor] as { event?: string }).event ?? "")
      : "";
  /** Źródło wartości pola przy starcie ze zdarzenia: w oknie ustawień pola w kreatorze. */
  const valueSource = (f: FormField) => {
    const raw = trigger.params?.[f.key];
    const isEvent = raw !== null && typeof raw === "object";
    const ref = isEvent ? String((raw as { event?: string }).event ?? "") : "";
    const put = (v: unknown) =>
      set({ params: { ...(trigger.params ?? {}), [f.key]: v } });
    return (
      <div className="space-y-1.5">
        <Segmented<"const" | "event">
          label={f.label}
          value={isEvent ? "event" : "const"}
          onChange={(mode) => put(mode === "event" ? { event: "" } : "")}
          options={[
            {
              value: "const",
              label: t("process.trigger.use_constant"),
              icon: PenLine,
            },
            {
              value: "event",
              label: t("process.trigger.use_event_field"),
              icon: Zap,
            },
          ]}
        />
        {isEvent ? (
          <>
            <InputField
              label={`${f.label} ← ${t("process.trigger.from_event")}`}
              value={ref}
              required
              placeholder={t("process.trigger.event_field_placeholder")}
              error={
                ref.trim()
                  ? undefined
                  : t("process.trigger.event_field_missing")
              }
              onChange={(v) => put({ event: v })}
            />
            <button
              type="button"
              className="text-xs link"
              onClick={() => setPickFor(f.key)}
            >
              {t("process.trigger.pick_event_field")}
            </button>
            {f.type === "table" &&
              ref.trim() &&
              (f.columns ?? []).length > 0 && (
                <div className="space-y-1 rounded-lg border border-border p-2">
                  <p className="text-xs text-muted">
                    {t("process.trigger.columns_from_row")}
                  </p>
                  {(f.columns ?? []).map((c) => {
                    const cols = ((raw as { columns?: Record<string, string> })
                      .columns ?? {}) as Record<string, string>;
                    const setCol = (path: string) => {
                      const next = { ...cols };
                      if (path) next[c.key] = path;
                      else delete next[c.key];
                      put({
                        event: ref,
                        ...(Object.keys(next).length ? { columns: next } : {}),
                      });
                    };
                    return (
                      <div key={c.key} className="flex items-end gap-2">
                        <div className="min-w-0 flex-1">
                          <InputField
                            label={`${c.label || c.key} ← ${t("process.trigger.from_event")}`}
                            value={cols[c.key] ?? ""}
                            placeholder={t("process.trigger.column_auto")}
                            onChange={setCol}
                          />
                        </div>
                        <button
                          type="button"
                          className="mb-2 text-xs link"
                          onClick={() =>
                            setPickColumn({ key: f.key, column: c.key })
                          }
                        >
                          {t("process.trigger.pick_event_field")}
                        </button>
                      </div>
                    );
                  })}
                </div>
              )}
          </>
        ) : (
          <InputField
            label={f.label}
            value={String(raw ?? "")}
            onChange={put}
          />
        )}
      </div>
    );
  };
  return (
    <>
      <div className="flex flex-col items-start gap-1">
        <span aria-hidden className="text-sm text-muted">
          {t("process.trigger.kind")}
        </span>
        <Segmented<TriggerKind>
          label={t("process.trigger.kind")}
          value={trigger.kind}
          onChange={(kind) => set({ kind })}
          options={TRIGGER_KINDS.map((k) => ({
            value: k,
            label: t(`process.trigger.${k}`),
            icon: TRIGGER_ICONS[k],
          }))}
        />
      </div>
      {trigger.kind === "manual" && (
        <p className="text-sm text-muted">
          {t("process.trigger.manual_hint")}{" "}
          <Link
            to={`/config/triggers/new?kind=schedule&process=${process.id}`}
            className="link"
          >
            {t("process.trigger.add_schedule")}
          </Link>
        </p>
      )}
      {trigger.kind === "process" && (
        <p className="text-sm text-muted">
          {t("process.trigger.process_hint")}
        </p>
      )}
      {trigger.kind === "event" && (
        <div className="space-y-2">
          <InputField
            label={t("process.trigger.event_name")}
            value={trigger.event}
            required
            placeholder={t("process.trigger.event_placeholder")}
            onChange={(event) => set({ event })}
          />
          <KnownEvents
            current={trigger.event}
            onPick={(event) => set({ event })}
          />
        </div>
      )}
      <div className="space-y-1">
        <span className="text-sm text-muted">
          {t("process.inputs.title")}
        </span>
        <InputsEditor
          initial={form}
          onChange={onForm}
          extra={trigger.kind === "event" ? valueSource : undefined}
        />
      </div>
      {pickColumn && (
        <EventFieldPicker
          open
          onClose={() => setPickColumn(null)}
          label={
            (fields.find((f) => f.key === pickColumn.key)?.columns ?? []).find(
              (c) => c.key === pickColumn.column,
            )?.label ?? pickColumn.column
          }
          value={String(
            ((
              trigger.params?.[pickColumn.key] as
                { columns?: Record<string, string> } | undefined
            )?.columns ?? {})[pickColumn.column] ?? "",
          )}
          event={trigger.event}
          table={false}
          rowOf={String(
            (trigger.params?.[pickColumn.key] as { event?: string } | undefined)
              ?.event ?? "",
          )}
          onPick={(p) => {
            const cur = (trigger.params?.[pickColumn.key] ?? { event: "" }) as {
              event: string;
              columns?: Record<string, string>;
            };
            set({
              params: {
                ...(trigger.params ?? {}),
                [pickColumn.key]: {
                  ...cur,
                  columns: { ...(cur.columns ?? {}), [pickColumn.column]: p },
                },
              },
            });
            setPickColumn(null);
          }}
        />
      )}
      {pickField && pickFor && (
        <EventFieldPicker
          open
          onClose={() => setPickFor(null)}
          label={pickField.label}
          value={pickValue}
          event={trigger.event}
          table={pickField.type === "table"}
          onPick={(p) => {
            set({
              params: { ...(trigger.params ?? {}), [pickFor]: { event: p } },
            });
            setPickFor(null);
          }}
        />
      )}
    </>
  );
}

/** Parametry wejściowe procesu `/processes/:processId/inputs`: proste pola budowane tym samym kreatorem co formularze. */
export function ProcessInputsPage() {
  const t = useT();
  const [form, setForm] = useState<Form | null>(null);
  return (
    <ProcessForm
      title={t("process.inputs.title")}
      build={() =>
        form
          ? (spec) => ({
              ...spec,
              inputs: cleanForm(
                form,
                new Set(
                  allFields(spec.inputs ?? { sections: [] }).map((f) => f.key),
                ),
              ),
            })
          : null
      }
    >
      {(p) => (
        <InputsEditor initial={formOf(p.spec.inputs)} onChange={setForm} />
      )}
    </ProcessForm>
  );
}

function InputsEditor({
  initial,
  onChange,
  extra,
}: {
  initial: Form;
  onChange: (f: Form) => void;
  extra?: (f: FormField) => ReactNode;
}) {
  const [form, setForm] = useState(initial);
  return (
    <FormBuilder
      form={form}
      mode="params"
      extra={extra}
      onChange={(f) => {
        setForm(f);
        onChange(f);
      }}
    />
  );
}

/** Bloczek startowy `/processes/:processId/start`: co uruchamia proces. */
export function ProcessStartPage() {
  const t = useT();
  const [trigger, setTrigger] = useState<Trigger | null>(null);
  const [form, setForm] = useState<Form | null>(null);
  const build = () =>
    trigger || form
      ? (spec: ProcessSpec): ProcessSpec => {
          const before = allFields(form ?? formOf(spec.inputs));
          const inputs = form
            ? cleanForm(
                form,
                new Set(
                  allFields(spec.inputs ?? { sections: [] }).map((f) => f.key),
                ),
              )
            : spec.inputs;
          const next = { ...spec, ...(form ? { inputs } : {}) };
          const current = trigger ?? triggerOf(spec);
          if (!current.params)
            return { ...next, ...(trigger ? { trigger } : {}) };
          // nowe pola dostają klucze z etykiet dopiero przy zapisie: wartości startowe przechodzą na nowe klucze, usunięte pola odpadają
          const after = inputs ? allFields(inputs) : before;
          const params: Record<string, unknown> = {};
          before.forEach((f, i) => {
            const key = after[i]?.key;
            if (key && f.key in current.params!)
              params[key] = current.params![f.key];
          });
          return { ...next, trigger: { ...current, params } };
        }
      : null;
  return (
    <ProcessForm title={t("process.trigger")} build={build}>
      {(p) => (
        <TriggerFields
          process={p}
          form={form ?? formOf(p.spec.inputs)}
          onChange={setTrigger}
          onForm={setForm}
        />
      )}
    </ProcessForm>
  );
}
