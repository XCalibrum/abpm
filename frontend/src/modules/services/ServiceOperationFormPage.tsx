// SPDX-License-Identifier: LicenseRef-ABPM
import { textField, useAssistantForm } from "@/shared/assistantForm";
import { Plus, Trash2 } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Alert, Button, Card, ChoiceField, ConfirmDialog, FormPage, InputField, Segmented, Switch, TextArea, Editing } from "@/modules/design_system";
import { api, ApiError, humanMessage } from "@/shared/api";
import { useLocalized } from "@/shared/fieldTranslations";
import { useT } from "@/shared/i18n";
import { AdvancedOnly } from "@/modules/shell";
import { emptyParam, paramBody, paramDraft, paramSchema, type Location, type ParamDraft, type ParamType } from "./paramDraft";
import { BrokerOperationForm, isBroker } from "./BrokerPages";
import { isConnector } from "./connectors";
import { QueryOperationForm } from "./QueryOperationForm";
import { EffectClassField } from "./EffectClassField";
import { FreshField } from "./FreshField";
import { HoldField, holdMinutes } from "./HoldField";
import { ControlArgsField } from "./ControlArgsField";
import { HeadersField } from "./HeadersField";
import type { EffectClass, MockExample, ServiceItem } from "./servicesApi";

type Method = "GET" | "POST" | "PUT" | "PATCH" | "DELETE" | "HEAD" | "OPTIONS";

const METHODS: Method[] = ["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"];
const LOCATIONS: Location[] = ["path", "query", "header"];
const TYPES: ParamType[] = ["string", "number", "integer", "boolean", "array"];

function safeSchema(param: ParamDraft): Record<string, unknown> {
  try {
    return paramSchema(param);
  } catch {
    return {};
  }
}

/** Widoczny podpis nad przełącznikiem (sam `Segmented` ma nazwę tylko dla czytników). */
function Labeled({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-1">
      <span className="text-sm text-muted">{label}</span>
      {children}
    </div>
  );
}

class OperationFormError extends Error {}

/** Nazwy z klamer w ścieżce, np. `/tasks/{id}/notes/{note}` daje `id`, `note`. */
interface MockDraft {
  name: string;
  status: string;
  body: string;
  when_field: string;
  when_equals: string;
}

const mockDraft = (m: MockExample): MockDraft => ({ name: m.name, status: String(m.status), body: m.body === null || m.body === undefined ? "" : JSON.stringify(m.body, null, 2), when_field: m.when_field, when_equals: m.when_equals });
const mockBody = (m: MockDraft): MockExample => ({ name: m.name.trim(), status: Number.parseInt(m.status, 10) || 200, body: m.body.trim() ? JSON.parse(m.body) : null, when_field: m.when_field.trim(), when_equals: m.when_equals });

export function pathVars(path: string): string[] {
  return [...new Set([...path.matchAll(/\{([^{}/\s]+)\}/g)].map((m) => m[1]!))];
}

const POLISH: Record<string, string> = { ą: "a", ć: "c", ę: "e", ł: "l", ń: "n", ó: "o", ś: "s", ź: "z", ż: "z" };

/** Identyfikator operacji z tytułu: małe litery, cyfry i podkreślenia, zaczyna się od litery. */
export function slugifyOperation(text: string): string {
  const slug = text
    .toLowerCase()
    .replace(/[ąćęłńóśźż]/g, (c) => POLISH[c] ?? c)
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "")
    .slice(0, 64);
  return /^[a-z]/.test(slug) ? slug : slug ? `op_${slug}`.slice(0, 64) : "";
}

function jsonText(value: unknown): string {
  return value == null ? "" : JSON.stringify(value, null, 2);
}

function objectFromJson(text: string, label: string, required = false): Record<string, unknown> | null {
  if (!text.trim()) {
    if (required) throw new OperationFormError(label);
    return null;
  }
  const parsed: unknown = JSON.parse(text);
  if (typeof parsed !== "object" || parsed === null || Array.isArray(parsed)) {
    throw new OperationFormError(label);
  }
  return parsed as Record<string, unknown>;
}

export function ServiceOperationFormPage() {
  const t = useT();
  const navigate = useNavigate();
  const { serviceId = "", operation = "new" } = useParams();
  const editing = operation !== "new" && operation !== "edit";
  const [service, setService] = useState<ServiceItem | null>(null);
  const [identifier, setIdentifier] = useState("");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [method, setMethod] = useState<Method>("GET");
  const [path, setPath] = useState("/");
  const [headers, setHeaders] = useState<Record<string, string>>({});
  const [readOnly, setReadOnly] = useState(true);
  const [effectClass, setEffectClass] = useState<EffectClass>("unknown");
  const [hold, setHold] = useState("");
  const [freshSeconds, setFreshSeconds] = useState("");
  const [enabled, setEnabled] = useState(true);
  const [params, setParams] = useState<ParamDraft[]>([]);
  const [bodySchema, setBodySchema] = useState("");
  const [bodyRequired, setBodyRequired] = useState(false);
  const [responseSchema, setResponseSchema] = useState("");
  const [responseExample, setResponseExample] = useState("");
  const [errorSchema, setErrorSchema] = useState("");
  const [errorExample, setErrorExample] = useState("");
  const [mockExamples, setMockExamples] = useState<MockDraft[]>([]);
  /** przykład MOCK, który zwraca ta operacja („” = wg reguły albo pierwszy), zapis w `settings.mock_active` usługi */
  const [activeMock, setActiveMock] = useState("");
  const mockNames = mockExamples.map((m) => m.name.trim()).filter(Boolean);
  const updateMock = (index: number, changes: Partial<MockDraft>) => setMockExamples((all) => all.map((m, i) => (i === index ? { ...m, ...changes } : m)));
  const [control, setControl] = useState<Record<string, boolean>>({});
  const [errors, setErrors] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [deleting, setDeleting] = useState(false);
  /** czyja operacja jest w polach */
  const [filled, setFilled] = useState<string | null>(null);
  const [identifierError, setIdentifierError] = useState<string | null>(null);
  const back = `/config/services/${serviceId}`;

  useEffect(() => {
    api<ServiceItem>(`/services/${serviceId}`).then(
      setService,
      (error: unknown) => setErrors([humanMessage(error)]),
    );
  }, [serviceId]);

  const existing = service?.operations?.find((item) => item.name === operation);
  useEffect(() => {
    if (!editing || !service) return;
    if (!existing) {
      setErrors([t("errors.not_found")]);
      return;
    }
    if (isConnector(service)) return;
    if (existing.protocol !== "rest" && !isBroker(service)) {
      setErrors([t("svc.operation.rest_only")]);
      return;
    }
    setIdentifier(existing.name);
    setTitle(existing.title);
    setDescription(existing.description);
    setMethod(existing.method as Method);
    setPath(existing.path);
    setHeaders(existing.headers ?? {});
    setReadOnly(existing.read_only);
    setEffectClass(existing.effect_class ?? "unknown");
    setHold(existing.hold_minutes ? String(existing.hold_minutes) : "");
    setFreshSeconds(existing.fresh_seconds ? String(existing.fresh_seconds) : "");
    setEnabled(existing.enabled);
    setControl(existing.control ?? {});
    setParams(existing.params.map(paramDraft));
    setBodySchema(jsonText(existing.body_schema));
    setBodyRequired(existing.body_required);
    setResponseSchema(jsonText(existing.response_schema));
    setResponseExample(jsonText(existing.response_example));
    setErrorSchema(jsonText(existing.error_schema));
    setErrorExample(jsonText(existing.error_example));
    setMockExamples((existing.mock_examples ?? []).map(mockDraft));
    setActiveMock(service.settings.mock_active?.[existing.name] ?? "");
    setFilled(existing.name);
  }, [editing, existing, service, t]);

  const submit = async () => {
    setBusy(true);
    setErrors([]);
    setIdentifierError(null);
    try {
      if (!editing && !(identifier.trim() || slugifyOperation(title))) {
        setIdentifierError(t("svc.operation.identifier_hint"));
        return false;
      }
      const operationBody = {
        title,
        description,
        protocol: "rest",
        method,
        path,
        headers,
        params: params.map(paramBody),
        body_schema: objectFromJson(bodySchema, t("svc.operation.body_section")),
        body_required: bodySchema.trim() ? bodyRequired : false,
        response_schema: objectFromJson(responseSchema, t("svc.operation.response_schema")),
        response_example: responseExample.trim() ? JSON.parse(responseExample) : null,
        error_schema: objectFromJson(errorSchema, t("svc.operation.error_schema")),
        error_example: errorExample.trim() ? JSON.parse(errorExample) : null,
        mock_examples: mockExamples.map(mockBody),
        read_only: readOnly,
        effect_class: effectClass,
        hold_minutes: holdMinutes(hold, effectClass, readOnly),
        fresh_seconds: Number(freshSeconds) || 0,
        enabled,
        control,
      };
      const opName = editing ? operation : identifier.trim() || slugifyOperation(title);
      if (editing) {
        await api(`/services/${serviceId}/operations/${operation}`, { method: "PUT", body: operationBody });
      } else {
        await api(`/services/${serviceId}/operations`, {
          method: "POST",
          body: { name: opName, operation: operationBody },
        });
      }
      // wybór przykładu MOCK należy do operacji, ale zapisuje się w ustawieniach usługi
      const chosen = mockNames.includes(activeMock) ? activeMock : "";
      const current = service?.settings.mock_active ?? {};
      if (service && (current[opName] ?? "") !== chosen) {
        const rest = Object.fromEntries(Object.entries(current).filter(([name]) => name !== opName));
        await api(`/services/${serviceId}`, { method: "PATCH", body: { settings: { ...service.settings, mock_active: chosen ? { ...rest, [opName]: chosen } : rest } } });
      }
      if (!editing) navigate(back, { replace: true });
      return true;
    } catch (error) {
      const nameIssue = error instanceof ApiError ? error.issues.find((issue) => issue.path === "name") : undefined;
      if (nameIssue) setIdentifierError(t("svc.operation.identifier_hint"));
      setErrors(
        nameIssue && error instanceof ApiError && error.issues.length === 1
          ? []
          : error instanceof SyntaxError
          ? [t("svc.operation.bad_json")]
          : error instanceof OperationFormError
            ? [error.message]
          : error instanceof ApiError && error.issues.length
            ? error.issues.map((issue) => (issue.path ? `${issue.path}: ${issue.message}` : issue.message))
            : [humanMessage(error)],
      );
      return false;
    } finally {
      setBusy(false);
    }
  };

  const remove = async () => {
    try {
      await api(`/services/${serviceId}/operations/${operation}`, { method: "DELETE" });
      navigate(back, { replace: true });
    } catch (error) {
      setErrors([humanMessage(error)]);
      setDeleting(false);
    }
  };

  const shownService = useLocalized(service ? `service:${service.id}:name` : null, service?.name ?? "");
  useAssistantForm(
    service && !isBroker(service) && !isConnector(service)
      ? { fields: [textField("title", t("svc.operation.title"), title, setTitle, { required: true }), textField("description", t("svc.operation.description"), description, setDescription)] }
      : null,
  );
  if (!service) return errors.length ? <Alert>{errors[0]}</Alert> : null;
  // usługa systemu z dodatku (np. baza danych): operacja to zapytanie
  if (isConnector(service)) return editing && !existing ? <Alert>{t("errors.not_found")}</Alert> : <QueryOperationForm key={operation} service={service} operation={editing ? operation : null} />;
  const vars = pathVars(path);
  const onPathChange = (next: string) => {
    setPath(next);
    const wanted = pathVars(next);
    setParams((current) => {
      const have = new Set(current.filter((p) => p.location === "path").map((p) => p.name));
      // parametr ścieżki, który zniknął z adresu i nie ma opisu, usuwamy razem z nim
      const kept = current.filter((p) => p.location !== "path" || wanted.includes(p.name) || p.description.trim() || !pathVars(path).includes(p.name));
      const added = wanted.filter((name) => !have.has(name)).map((name) => ({ ...emptyParam(), name, location: "path" as Location, required: true }));
      return added.length || kept.length !== current.length ? [...kept, ...added] : current;
    });
  };
  const insertVar = (name: string) => onPathChange(`${path.replace(/\/+$/, "")}/{${name}}`);
  const updateParam = (index: number, patch: Partial<ParamDraft>) =>
    setParams((current) => current.map((param, i) => (i === index ? { ...param, ...patch } : param)));

  // usługa brokera (Kafka, RabbitMQ): operacja to publikacja wiadomości, osobny formularz
  if (service && isBroker(service)) return <BrokerOperationForm service={service} operation={editing ? operation : null} />;

  return (
    <FormPage
      title={editing ? title || operation : t("svc.operation.add")}
      crumbs={[
        { label: t("nav.services"), to: "/config/services" },
        { label: shownService, to: back },
      ]}
      cancelTo={back}
      onSubmit={submit}
      autoSave={editing ? (filled === operation ? [title, description, method, path, headers, readOnly, effectClass, hold, freshSeconds, enabled, params, bodySchema, bodyRequired, responseSchema, responseExample, errorSchema, errorExample, mockExamples, activeMock, control] : null) : undefined}
      submitLabel={editing ? undefined : t("agent.create")}
      busy={busy}
      errors={errors}
      extraActions={
        editing && (
          <Editing><Button variant="ghost" aria-label={t("svc.operation.delete")} onClick={() => setDeleting(true)}>
            <Trash2 size={14} aria-hidden />
          </Button></Editing>
        )
      }
    >
      <Switch checked={enabled} onChange={setEnabled} label={t("svc.operation.enabled")} />

      <Card title={t("cred.section.basics")} collapseKey="service.operation.basics" invalid={identifierError ? [identifierError] : undefined}>
        {!editing && (
          <InputField
            label={t("svc.operation.identifier")}
            value={identifier}
            onChange={setIdentifier}
            placeholder={slugifyOperation(title) || "get_task"}
            error={identifierError}
          />
        )}
        <InputField label={t("svc.operation.title")} translateRef={editing ? `service:${serviceId}:op:${operation}:title` : undefined} value={title} onChange={setTitle} required />
        <TextArea label={t("svc.operation.description")} translateRef={editing ? `service:${serviceId}:op:${operation}:description` : undefined} value={description} onChange={setDescription} rows={3} />
      </Card>

      <Card title={t("cred.section.config")} collapseKey="service.operation.config">
        <Labeled label={t("svc.operation.method")}>
          <Segmented<Method>
            label={t("svc.operation.method")}
            value={method}
            onChange={setMethod}
            options={METHODS.map((value) => ({ value, label: value }))}
          />
        </Labeled>
        <div className="space-y-1.5">
          <InputField label={t("svc.operation.path")} value={path} onChange={onPathChange} required placeholder="/tasks/{id}" />
          <p className="text-xs text-muted">{t("svc.operation.path_hint")}</p>
          {params.some((p) => p.location === "path" && p.name && !vars.includes(p.name)) && (
            <div className="flex flex-wrap gap-1.5">
              {params
                .filter((p) => p.location === "path" && p.name && !vars.includes(p.name))
                .map((p) => (
                  <Button key={p.name} onClick={() => insertVar(p.name)}>
                    {t("svc.operation.path_insert", { name: `{${p.name}}` })}
                  </Button>
                ))}
            </div>
          )}
        </div>
        <Switch checked={readOnly} onChange={setReadOnly} label={t("svc.operation.read_only")} />
        {readOnly ? <FreshField value={freshSeconds} onChange={setFreshSeconds} serviceId={serviceId} operation={editing ? operation : null} /> : <EffectClassField value={effectClass} onChange={setEffectClass} />}
        {!readOnly && effectClass === "irreversible" && <HoldField value={hold} onChange={setHold} />}
        {editing && <ControlArgsField args={existing?.control_args ?? []} value={control} onChange={setControl} />}

        <HeadersField value={headers} onChange={setHeaders} collapseKey="service.operation.headers" />

        <Card
          title={t("svc.operation.params")}
          collapseKey="service.operation.params"
          summary={params.map((param) => param.label || param.name).filter(Boolean).join(", ")}
          className="bg-bg"
          actions={
            <Button variant="ghost" onClick={() => setParams((current) => [...current, emptyParam()])}>
              <Plus size={14} aria-hidden />
              {t("svc.operation.param_add")}
            </Button>
          }
        >
          {params.map((param, index) => (
            <div key={index} className="space-y-4 rounded-md border border-border p-3">
              <div className="flex items-center justify-between gap-2">
                <span className="flex items-center gap-2 text-sm font-medium">
                  <span className="rounded bg-raised px-1.5 py-0.5 font-mono text-[10px] font-semibold uppercase text-muted">{t(`svc.operation.location.${param.location}`)}</span>
                  {param.label || param.name || `#${index + 1}`}
                </span>
                <Button variant="ghost" aria-label={t("svc.operation.param_remove", { name: param.name || index + 1 })} onClick={() => setParams((current) => current.filter((_, i) => i !== index))}>
                  <Trash2 size={14} aria-hidden />
                </Button>
              </div>
              <div className="grid gap-3 sm:grid-cols-2">
                <InputField label={t("svc.operation.param_label")} value={param.label} placeholder={param.name} onChange={(label) => updateParam(index, { label })} />
                <InputField label={t("svc.operation.param_name")} value={param.name} onChange={(name) => updateParam(index, { name })} required />
              </div>
              {param.location === "path" && param.name && !vars.includes(param.name) && (
                <p className="text-sm text-warning">{t("svc.operation.path_missing", { name: param.name, placeholder: `{${param.name}}` })}</p>
              )}
              <div className="flex flex-wrap items-end gap-x-6 gap-y-3">
                <Labeled label={t("svc.operation.param_location")}>
                  <Segmented<Location>
                    label={t("svc.operation.param_location")}
                    value={param.location}
                    onChange={(location) => updateParam(index, { location, required: location === "path" || param.required })}
                    options={LOCATIONS.map((value) => ({ value, label: t(`svc.operation.location.${value}`) }))}
                  />
                </Labeled>
                <Labeled label={t("svc.operation.param_type")}>
                  <Segmented<ParamType>
                    label={t("svc.operation.param_type")}
                    value={param.type}
                    onChange={(type) => updateParam(index, { type })}
                    options={TYPES.map((value) => ({ value, label: t(`svc.operation.type.${value}`) }))}
                  />
                </Labeled>
                <Switch checked={param.required} onChange={(required) => updateParam(index, { required })} label={t("svc.operation.param_required", { name: param.name || index + 1 })} />
              </div>
              <InputField label={t("svc.operation.param_description")} value={param.description} onChange={(description) => updateParam(index, { description })} />
              <details className="group rounded-md border border-border" open={Boolean(param.options || param.min || param.max || param.def || param.fixed)}>
                <summary className="cursor-pointer select-none px-3 py-2 text-sm text-muted">{t("svc.operation.param_more")}</summary>
                <div className="space-y-3 border-t border-border p-3">
                  {param.type === "array" && param.location === "query" && (
                    <Labeled label={t("svc.operation.param_style")}>
                      <Segmented<"repeat" | "csv">
                        label={t("svc.operation.param_style")}
                        value={param.style}
                        onChange={(style) => updateParam(index, { style })}
                        options={(["csv", "repeat"] as const).map((value) => ({ value, label: t(`svc.operation.style.${value}`) }))}
                      />
                    </Labeled>
                  )}
                  {(param.type === "string" || param.type === "array") && <InputField label={t("svc.operation.param_options")} value={param.options} onChange={(options) => updateParam(index, { options })} />}
                  {(param.type === "number" || param.type === "integer") && (
                    <div className="grid grid-cols-2 gap-3">
                      <InputField label={t("svc.operation.param_min")} value={param.min} onChange={(min) => updateParam(index, { min })} />
                      <InputField label={t("svc.operation.param_max")} value={param.max} onChange={(max) => updateParam(index, { max })} />
                    </div>
                  )}
                  <InputField label={t("svc.operation.param_default")} value={param.def} onChange={(def) => updateParam(index, { def })} />
                  <InputField label={t("svc.operation.param_fixed")} value={param.fixed} onChange={(fixed) => updateParam(index, { fixed })} />
                  <AdvancedOnly>
                    <TextArea label={t("svc.operation.param_advanced")} value={param.raw ?? JSON.stringify(safeSchema(param), null, 2)} onChange={(raw) => updateParam(index, { raw })} rows={4} mono />
                  </AdvancedOnly>
                </div>
              </details>
            </div>
          ))}
        </Card>

        <Card title={t("svc.operation.body_section")} collapseKey="service.operation.body" className="bg-bg">
          <TextArea label={t("svc.operation.body_schema")} value={bodySchema} onChange={setBodySchema} rows={5} mono placeholder={'{\n  "type": "object",\n  "properties": {}\n}'} />
          {bodySchema.trim() && <Switch checked={bodyRequired} onChange={setBodyRequired} label={t("svc.operation.body_required")} />}
        </Card>
      </Card>

      <Card title={t("svc.operation.responses")} collapseKey="service.operation.responses">
        <Card title={t("svc.operation.success_response")} collapseKey="service.operation.success" className="bg-bg">
          <TextArea label={t("svc.operation.response_schema")} value={responseSchema} onChange={setResponseSchema} rows={5} mono />
          <TextArea label={t("svc.operation.response_example")} value={responseExample} onChange={setResponseExample} rows={5} mono />
        </Card>
        <Card title={t("svc.operation.error_response")} collapseKey="service.operation.error" className="bg-bg">
          <TextArea label={t("svc.operation.error_schema")} value={errorSchema} onChange={setErrorSchema} rows={5} mono />
          <TextArea label={t("svc.operation.error_example")} value={errorExample} onChange={setErrorExample} rows={5} mono />
        </Card>
      </Card>

      <Card
        title={t("svc.mock_examples")}
        collapseKey="service.operation.mock"
        summary={mockNames.join(", ")}
        actions={
          <Button variant="ghost" onClick={() => setMockExamples([...mockExamples, { name: "", status: "200", body: "", when_field: "", when_equals: "" }])}>
            <Plus size={14} aria-hidden />
            {t("svc.mock_examples.add")}
          </Button>
        }
      >
        {mockExamples.map((m, index) => (
          <div key={index} className="space-y-3 rounded-md border border-border p-3">
            <div className="grid grid-cols-[1fr_6rem_auto] items-end gap-3">
              <InputField label={t("svc.mock_examples.name")} value={m.name} onChange={(name) => updateMock(index, { name })} />
              <InputField label={t("svc.mock_examples.status")} value={m.status} onChange={(status) => updateMock(index, { status })} />
              <Button variant="ghost" aria-label={t("svc.mock_examples.remove", { name: m.name || String(index + 1) })} onClick={() => setMockExamples(mockExamples.filter((_, i) => i !== index))}>
                <Trash2 size={14} aria-hidden />
              </Button>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <InputField label={t("svc.mock_examples.when_field")} value={m.when_field} onChange={(when_field) => updateMock(index, { when_field })} placeholder="body.CaseType" />
              <InputField label={t("svc.mock_examples.when_equals")} value={m.when_equals} onChange={(when_equals) => updateMock(index, { when_equals })} />
            </div>
            <TextArea label={t("svc.mock_examples.body")} value={m.body} onChange={(body) => updateMock(index, { body })} rows={5} mono />
          </div>
        ))}
        {mockNames.length > 1 && (
          <ChoiceField
            label={t("op.mock.active")}
            value={mockNames.includes(activeMock) ? activeMock : ""}
            onChange={setActiveMock}
            choices={[{ value: "", label: t("op.mock.by_rule") }, ...mockNames.map((name) => ({ value: name, label: name }))]}
          />
        )}
      </Card>

      <ConfirmDialog
        open={deleting}
        onOpenChange={setDeleting}
        title={t("svc.operation.delete_title")}
        message={t("svc.operation.delete_confirm", { name: title })}
        confirmLabel={t("common.delete")}
        onConfirm={remove}
      />
    </FormPage>
  );
}
