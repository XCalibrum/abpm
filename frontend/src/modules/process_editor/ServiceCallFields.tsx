// SPDX-License-Identifier: LicenseRef-ABPM
import { Pencil } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Button, Card, FieldPickerDialog, PickerChoiceField, Segmented, type PickerSource } from "@/modules/design_system";
import { ENVIRONMENTS, type Operation, type ServiceItem } from "@/modules/services/servicesApi";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import type { Step } from "./processApi";
import { SkipHoldSwitch } from "./SkipHoldSwitch";
import { SourceButton } from "./SourcePicker";

/** Ustawienia kroku „Wywołaj usługę”: usługa, operacja i skąd brać każdy argument. */
export interface ServiceDraft {
  service_id: string;
  operation: string;
  params: Record<string, string>;
  skipHold: boolean;
  environment: string;
}

export const serviceDraftOf = (s: Step): ServiceDraft => ({ service_id: s.service_id ?? "", operation: s.service_operation ?? "", params: s.call_params ?? {}, skipHold: !!s.skip_hold, environment: s.service_environment ?? "" });

export const applyServiceDraft = (step: Step, d: ServiceDraft): Step => ({
  ...step,
  service_id: d.service_id || null,
  service_operation: d.operation,
  call_params: Object.fromEntries(Object.entries(d.params).filter(([, v]) => v.trim())),
  skip_hold: d.skipHold,
  service_environment: d.environment,
});

/** Środowisko wywołania: domyślne, wskazane (aktywne w usłudze) albo nazwa brana ze zmiennej procesu. */
function EnvironmentField({ service, value, onChange }: { service: ServiceItem; value: string; onChange: (next: string) => void }) {
  const t = useT();
  const fixed = ENVIRONMENTS.find((e) => value === `const:${e}`);
  const [variable, setVariable] = useState(!!value && !fixed);
  const choice = variable || (!!value && !fixed) ? "variable" : (fixed ?? "");
  const offered = ENVIRONMENTS.filter((e) => e === fixed || (!!service.settings?.environments?.[e]?.base_url && service.settings.environments[e].enabled !== false));
  return (
    <div className="flex flex-col gap-1">
      <span className="text-sm text-muted">{t("svc.call.environment")}</span>
      <Segmented<string>
        label={t("svc.call.environment")}
        value={choice}
        onChange={(next) => {
          setVariable(next === "variable");
          onChange(next === "variable" || !next ? "" : `const:${next}`);
        }}
        options={[{ value: "", label: t("svc.call.environment.default") }, ...offered.map((e) => ({ value: e as string, label: t(`svc.environment.${e}`) })), { value: "variable", label: t("svc.call.environment.variable") }]}
      />
      {choice === "variable" && (
        <>
          <SourceButton label={t("svc.call.environment")} value={value} onChange={onChange} />
          <p className="text-xs text-muted">{t("svc.call.environment.hint")}</p>
        </>
      )}
    </div>
  );
}

const SERVICE_SOURCE: PickerSource<{ id: string; name: string; folder_id?: string | null }> = { path: "/services", folderScope: "services", toItem: (s) => ({ id: s.id, label: s.name, folder_id: s.folder_id }) };

/** Jeden argument operacji: klucz w `call_params`, etykieta dla człowieka, typ i czy jest wymagany. */
export interface ArgRow {
  key: string;
  label: string;
  type: string;
  required: boolean;
  group: "params" | "body";
}

type Schema = { type?: string; title?: string; properties?: Record<string, Schema>; required?: string[] };
const MAX_ROWS = 200;

/** Pola ciała spłaszczone do ścieżek `body.a.b` (obiekty z `properties` rozwijają się, reszta to jedno pole). */
function bodyRows(schema: Schema | null, requiredBody: boolean): ArgRow[] {
  if (!schema) return [];
  const out: ArgRow[] = [];
  const walk = (node: Schema, path: string, parentRequired: boolean, depth: number) => {
    const props = node.properties;
    if (!props || depth >= 4) return;
    for (const [name, child] of Object.entries(props)) {
      if (out.length >= MAX_ROWS) return;
      const key = `${path}.${name}`;
      const required = parentRequired && !!node.required?.includes(name);
      if (child.type === "object" && child.properties) walk(child, key, required, depth + 1);
      else out.push({ key, label: child.title || name, type: child.type ?? "string", required, group: "body" });
    }
  };
  if (schema.properties) walk(schema, "body", true, 0);
  else out.push({ key: "body", label: "body", type: schema.type ?? "object", required: requiredBody, group: "body" });
  return out;
}

/** Argumenty operacji do wypełnienia: parametry (bez stałych) i pola ciała. */
export function argRows(op: Operation): ArgRow[] {
  const rows: ArgRow[] = op.params
    .filter((p) => p.fixed === undefined || p.fixed === null)
    .map((p) => ({ key: p.name, label: p.label || p.name, type: String((p.schema as { type?: string }).type ?? "string"), required: p.required, group: "params" as const }));
  if (op.protocol === "kafka" || op.protocol === "amqp") rows.push({ key: "key", label: "key", type: "string", required: false, group: "params" });
  return [...rows, ...bodyRows(op.body_schema as Schema | null, op.body_required)];
}

function useService(id: string): { service: ServiceItem | null; error: string } {
  const [state, setState] = useState<{ id: string; service: ServiceItem | null; error: string }>({ id: "", service: null, error: "" });
  useEffect(() => {
    if (!id) return;
    let live = true;
    api<ServiceItem>(`/services/${id}`).then(
      (service) => live && setState({ id, service, error: "" }),
      (e: unknown) => live && setState({ id, service: null, error: humanMessage(e) }),
    );
    return () => {
      live = false;
    };
  }, [id]);
  return id && state.id === id ? { service: state.service, error: state.error } : { service: null, error: "" };
}

export function ServiceCallFields({ draft, setDraft }: { draft: ServiceDraft; setDraft: (d: ServiceDraft) => void }) {
  const t = useT();
  const { service, error } = useService(draft.service_id);
  const [picking, setPicking] = useState(false);
  const operations = useMemo(() => (service?.operations ?? []).filter((o) => o.enabled || o.name === draft.operation), [service, draft.operation]);
  const op = operations.find((o) => o.name === draft.operation);
  const rows = useMemo(() => (op ? argRows(op) : []), [op]);
  const set = (change: Partial<ServiceDraft>) => setDraft({ ...draft, ...change });
  const opLabel = (o: Operation) => o.title || o.name;
  const filled = rows.filter((r) => draft.params[r.key]?.trim()).length;
  const missing = rows.filter((r) => r.required && !draft.params[r.key]?.trim()).length;
  return (
    <div className="space-y-4">
      <Card title={t("svc.call.sec.service")} collapseKey="step.service_call.service" summary={service ? `${service.name}${op ? ` · ${opLabel(op)}` : ""}` : t("svc.call.sum.none")}>
        {error && <p className="text-sm text-danger">{error}</p>}
        <PickerChoiceField label={t("svc.call.service")} source={SERVICE_SOURCE} value={draft.service_id || null} currentLabel={service?.name} onChange={(id) => set({ service_id: id, operation: "", params: {}, environment: "" })} empty={<p className="text-sm text-muted">{t("svc.call.none")}</p>} />
        {service && <EnvironmentField key={service.id} service={service} value={draft.environment} onChange={(environment) => set({ environment })} />}
        {service && (
          <div className="space-y-1">
            <p className="text-sm text-muted">{t("svc.call.operation")}</p>
            <Button onClick={() => setPicking(true)} aria-label={t("svc.call.operation_pick")}>
              <Pencil size={14} aria-hidden />
              {op ? (op.protocol === "query" ? opLabel(op) : `${opLabel(op)} · ${op.method} ${op.path}`.trim()) : t("svc.call.operation_pick")}
            </Button>
            <FieldPickerDialog open={picking} onOpenChange={setPicking} fields={operations.map((o) => ({ key: o.name, label: opLabel(o) }))} recentKey={`svc.call.${service.id}`} title={t("svc.call.operation_pick")} onPick={(name) => set({ operation: name, params: name === draft.operation ? draft.params : {} })} />
            {op && (!!op.hold_minutes || draft.skipHold) && <SkipHoldSwitch checked={draft.skipHold} onChange={(skipHold) => set({ skipHold })} />}
            {operations.length === 0 && <p className="text-sm text-muted">{t("svc.call.no_operations")}</p>}
          </div>
        )}
      </Card>
      {op && (
        <Card title={t("svc.call.sec.args")} collapseKey="step.service_call.args" summary={rows.length === 0 ? t("svc.call.sum.no_args") : t("svc.call.sum.args", { filled, total: rows.length, missing })}>
          {rows.length === 0 && <p className="text-sm text-muted">{t("svc.call.no_args")}</p>}
          <div className="space-y-2">
            {rows.map((r) => (
              <div key={r.key} className="grid grid-cols-[minmax(0,1fr)_minmax(0,2fr)] items-center gap-2">
                <span className="min-w-0 truncate text-sm" title={r.key}>
                  {r.label}
                  {r.required && <span className="text-danger"> *</span>}
                </span>
                <SourceButton label={r.label} value={draft.params[r.key] ?? ""} onChange={(v) => set({ params: { ...draft.params, [r.key]: v } })} />
              </div>
            ))}
          </div>
          <p className="text-xs text-muted">{t("svc.call.result_hint")}</p>
        </Card>
      )}
    </div>
  );
}
