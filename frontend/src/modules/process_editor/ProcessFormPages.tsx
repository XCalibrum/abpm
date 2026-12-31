// SPDX-License-Identifier: LicenseRef-ABPM
import { textField, useAssistantForm } from "@/shared/assistantForm";
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { PenLine, Workflow, Zap } from "lucide-react";
import {
  Alert,
  Card,
  ChoiceList,
  FormPage,
  InputField,
  Segmented,
  Tabs,
  TextArea,
  IconField,
  TileIcon,
  PickerChoiceField,
  type PickerSource,
  Switch,
} from "@/modules/design_system";
import {
  allFields,
  cleanForm,
  FormBuilder,
  formOf,
  FormFill,
  isInput,
  ObjectChoice,
  ObjectFormPreview,
  type Form,
  type FormField,
  type Values,
} from "@/modules/forms";
import { PresenceMark, SyncNotice, useTouched } from "@/modules/presence";
import { api } from "@/shared/api";
import { useLocalized } from "@/shared/fieldTranslations";
import { useT } from "@/shared/i18n";
import { EventFieldPicker } from "./EventFieldPicker";
import {
  TRIGGER_KINDS,
  triggerOf,
  type ErrorHandling,
  type ProcessDetail,
  type ProcessSpec,
  type TriggerKind,
  processSource,
  type ProcessSummary,
} from "./processApi";
import { TRIGGER_ICONS } from "./triggerIcons";
import { useProcess } from "./useProcess";

/** Podwidok procesu z formularzem zapisującym całą definicję; po zapisie wraca do kanwy. */
export function ProcessForm({
  title,
  build,
  children,
  showAudit,
  sections,
}: {
  title: string;
  showAudit?: boolean;
  /** dzieci to same karty sekcji */
  sections?: boolean;
  build: (p: ProcessDetail) => ((spec: ProcessSpec) => ProcessSpec) | null;
  children: (p: ProcessDetail) => ReactNode;
}) {
  const t = useT();
  const navigate = useNavigate();
  const { processId = "" } = useParams();
  const touched = useTouched();
  const { process, error, saveErrors, save, conflict, stale, epoch, load, overwrite } = useProcess(processId, { dirty: touched.dirty });
  const [busy, setBusy] = useState(false);
  const shownName = useLocalized(process ? `process:${process.id}:name` : null, process?.name ?? "");
  if (!process) return error ? <Alert>{error}</Alert> : null;
  const base = `/processes/${process.id}`;
  const submit = async () => {
    const change = build(process);
    if (!change) return true;
    setBusy(true);
    const saved = await save(change);
    setBusy(false);
    if (saved) touched.reset();
    return !!saved;
  };
  const change = build(process);
  const reload = () => {
    touched.reset();
    void load();
  };
  const force = async () => {
    if (await overwrite()) navigate(base, { replace: true });
  };
  return (
    <FormPage
      title={title}
      crumbs={[
        { label: t("nav.processes"), to: "/processes" },
        { label: shownName, to: base },
      ]}
      cancelTo={base}
      onSubmit={submit}
      autoSave={change ? change(process.spec) : process.spec}
      busy={busy}
      errors={saveErrors}
      audit={showAudit ? process : undefined}
      sections={sections}
      extraActions={<PresenceMark kind="process" id={process.id} />}
    >
      <SyncNotice conflict={conflict} stale={stale} onLoad={reload} onOverwrite={() => void force()} />
      <div key={epoch} className="space-y-4" {...touched.props}>
        {children(process)}
      </div>
    </FormPage>
  );
}

type Properties = {
  name: string;
  description: string;
  error_handling: ErrorHandling;
  error_process_id: string | null;
  foreign_shell: boolean;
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
  const [fallback, setFallback] = useState<string | null>(null);
  const [defaultName, setDefaultName] = useState<string | null>(null);
  const others = useMemo(() => processSource([process.id]), [process.id]);
  useEffect(() => {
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
  useEffect(() => {
    if (!fallback) return;
    api<{ items: ProcessSummary[] }>(
      `/processes?ids=${encodeURIComponent(fallback)}&limit=1`,
    ).then(
      (r) => setDefaultName(r.items[0]?.name ?? null),
      () => setDefaultName(null),
    );
  }, [fallback]);
  // nazwa wybranego wcześniej procesu do napisu na przycisku
  const [pickedName, setPickedName] = useState<string | undefined>();
  useEffect(() => {
    if (!value.error_process_id) return;
    api<{ items: ProcessSummary[] }>(
      `/processes?ids=${encodeURIComponent(value.error_process_id)}&limit=1`,
    ).then(
      (r) => setPickedName(r.items[0]?.name),
      () => undefined,
    );
  }, [value.error_process_id]);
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
        <PickerChoiceField
          label={t("process.error_handling.pick")}
          source={others}
          value={value.error_process_id}
          currentLabel={pickedName}
          onChange={(id) => onChange({ error_process_id: id })}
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
    foreign_shell: process.spec.foreign_shell ?? false,
  });
  const set = (patch: Partial<Properties>) => {
    const next = { ...draft, ...patch };
    setDraft(next);
    onChange(next);
  };
  useAssistantForm({ fields: [textField("name", t("process.name"), draft.name, (name) => set({ name }), { required: true }), textField("description", t("process.description"), draft.description, (description) => set({ description }))] });
  return (
    <>
      <Card title={t("process.section.basics")} collapseKey="process.sections.basics">
        <div className="space-y-4">
          <InputField
            label={t("process.name")}
            translateRef={`process:${process.id}:name`}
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
            translateRef={`process:${process.id}:description`}
            value={draft.description}
            rows={4}
            onChange={(description) => set({ description })}
          />
        </div>
      </Card>
      <Card title={t("process.section.config")} collapseKey="process.sections.config">
        <div className="space-y-4">
          <ErrorHandlingField process={process} value={draft} onChange={set} />
          <Switch label={t("process.foreign_shell")} info={t("process.foreign_shell.info")} checked={draft.foreign_shell} onChange={(foreign_shell) => set({ foreign_shell })} />
        </div>
      </Card>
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
      sections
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

type KnownService = {
  id: string;
  name: string;
  event_name: string;
  folder_id?: string | null;
  config?: { cron?: string };
};

/** Wybór usługi wyzwalającej w oknie z szukaniem: wstawia nazwę zdarzenia, które usługa publikuje. */
function KnownEvents({
  current,
  onPick,
}: {
  current: string;
  onPick: (name: string) => void;
}) {
  const t = useT();
  // okno oddaje samo id, więc zdarzenia widzianych usług trzymamy obok
  const events = useRef(new Map<string, string>());
  const source = useMemo<PickerSource<KnownService>>(
    () => ({
      path: "/trigger-services?has_event=true",
      folderScope: "triggers",
      toItem: (s) => {
        events.current.set(s.id, s.event_name);
        return {
          id: s.id,
          label: s.name,
          detail: s.config?.cron ? `${s.event_name} · ${s.config.cron}` : s.event_name,
          folder_id: s.folder_id,
        };
      },
    }),
    [],
  );
  const [chosen, setChosen] = useState<KnownService | null>(null);
  useEffect(() => {
    if (!current) return setChosen(null);
    api<{ items: KnownService[] }>(
      `/trigger-services?event=${encodeURIComponent(current)}&limit=1`,
    ).then(
      (r) => setChosen(r.items[0] ?? null),
      () => setChosen(null),
    );
  }, [current]);
  return (
    <PickerChoiceField
      modalOnly
      labelHidden
      label={t("process.trigger.pick_event")}
      noneLabel={t("process.trigger.pick_event")}
      source={source}
      value={chosen?.event_name === current ? chosen.id : null}
      currentLabel={chosen?.name}
      onChange={(id) => onPick(events.current.get(id) ?? "")}
    />
  );
}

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
  const [tab, setTab] = useState<"data" | "fields">("fields");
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
  /** Start „Z obiektu” ma jeden parametr z rekordem wybranego obiektu, zmiana startu albo obiektu go podmienia. */
  const withRecord = (objectId: string, label: string) => {
    const old = trigger.object_id;
    const rest = form.sections
      .map((s) => ({
        ...s,
        fields: s.fields.filter(
          (f) => !(f.type === "record" && old && f.object_id === old),
        ),
      }))
      .filter((s) => s.fields.length > 0);
    const record: FormField = {
      key: "",
      label,
      type: "record",
      required: true,
      help: "",
      options: [],
      object_id: objectId,
    };
    onForm({
      ...form,
      sections: objectId
        ? [{ title: "", columns: 1, fields: [record] }, ...rest]
        : rest,
    });
  };
  const setKind = (kind: TriggerKind) => {
    if (trigger.kind === "object" && kind !== "object") {
      withRecord("", "");
      set({ kind, object_id: "" });
    } else set({ kind });
  };
  const fields = allFields(form);
  const isEventRef = (v: unknown) =>
    v !== null && typeof v === "object" && !Array.isArray(v) && "event" in v;
  /** Pola do wypełnienia stałymi danymi: bez tabel (wiersze dają kroki), rekordu startu „Z obiektu” i pól ze zdarzenia. */
  const constFields = fields.filter(
    (f) =>
      isInput(f) &&
      f.type !== "table" &&
      !(
        trigger.kind === "object" &&
        f.type === "record" &&
        f.object_id === trigger.object_id
      ) &&
      !isEventRef(trigger.params?.[f.key]),
  );
  const constValues: Values = Object.fromEntries(
    constFields.map((f) => [f.key, trigger.params?.[f.key]]),
  );
  const setConstants = (values: Values) => {
    const params = { ...(trigger.params ?? {}) };
    for (const f of constFields) {
      const v = values[f.key];
      if (v === undefined || v === null || v === "" || v === false || (Array.isArray(v) && v.length === 0))
        delete params[f.key];
      else params[f.key] = v;
    }
    set({ params });
  };
  /** Zmiana pól: stała usuniętego pola nie może przejść na nowe pole o tym samym kluczu. */
  const changeForm = (next: Form) => {
    const keys = new Set(allFields(next).map((f) => f.key));
    const params = trigger.params ?? {};
    if (Object.keys(params).some((k) => !keys.has(k)))
      set({
        params: Object.fromEntries(
          Object.entries(params).filter(([k]) => keys.has(k)),
        ),
      });
    onForm(next);
  };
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
          onChange={setKind}
          options={TRIGGER_KINDS.map((k) => ({
            value: k,
            label: t(`process.trigger.${k}`),
            icon: TRIGGER_ICONS[k],
          }))}
        />
      </div>
      {trigger.kind === "manual" && (
        <p className="text-sm text-muted">{t("process.trigger.manual_hint")}</p>
      )}
      {trigger.kind === "form" && (
        <div className="space-y-1">
          <p className="text-sm text-muted">{t("process.trigger.form_hint")}</p>
          <Link className="text-sm link" to="/config/triggers/new?kind=form">
            {t("process.trigger.form_new")}
          </Link>
        </div>
      )}
      {trigger.kind === "object" && (
        <div className="space-y-3">
          <ObjectChoice
            value={trigger.object_id ?? ""}
            onChange={(object_id, name) => {
              if (object_id === trigger.object_id) return;
              withRecord(object_id, name);
              set({ object_id });
            }}
          />
          {trigger.object_id && (
            <ObjectFormPreview objectId={trigger.object_id} />
          )}
        </div>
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
      <div className="space-y-2">
        <span className="text-sm text-muted">
          {t("process.inputs.title")}
        </span>
        {trigger.kind !== "process" && (
          <Tabs<"data" | "fields">
            label={t("process.inputs.title")}
            value={tab}
            onChange={setTab}
            items={[
              { value: "fields", label: t("forms_lib.fields_tab") },
              { value: "data", label: t("forms_lib.data") },
            ]}
          />
        )}
        {tab === "data" && trigger.kind !== "process" ? (
          constFields.length === 0 ? (
            <p className="text-sm text-muted">{t("forms_lib.no_fields")}</p>
          ) : (
            <FormFill
              form={{
                sections: [
                  {
                    title: "",
                    columns: 1,
                    fields: constFields.map((f) => ({
                      ...f,
                      required: false,
                      existing_only: true,
                    })),
                  },
                ],
              }}
              values={constValues}
              onChange={setConstants}
              label={t("forms_lib.data")}
            />
          )
        ) : (
          <InputsEditor
            scope={`process:${process.id}:in`}
            key={trigger.object_id ?? ""}
            initial={form}
            onChange={changeForm}
            editOnly={trigger.kind !== "process"}
            extra={trigger.kind === "event" ? valueSource : undefined}
          />
        )}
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
        <InputsEditor scope={`process:${p.id}:in`} initial={formOf(p.spec.inputs)} onChange={setForm} />
      )}
    </ProcessForm>
  );
}

function InputsEditor({
  initial,
  onChange,
  extra,
  scope,
  editOnly,
}: {
  editOnly?: boolean;
  scope: string;
  initial: Form;
  onChange: (f: Form) => void;
  extra?: (f: FormField) => ReactNode;
}) {
  const [form, setForm] = useState(initial);
  return (
    <FormBuilder
      translateScope={scope}
      form={form}
      mode="params"
      editOnly={editOnly}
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
