// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useMemo, useState } from "react";
import { useParams } from "react-router-dom";
import { ChoiceField, FormPage, InputField, Segmented, Switch, TextArea } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useLocalized } from "@/shared/fieldTranslations";
import { useT } from "@/shared/i18n";
import { ENVIRONMENTS, type ServiceItem } from "./servicesApi";
import { buildArgs, tryFields, valuesFromArgs, type TryField } from "./tryArgs";

type Mode = "form" | "json";

/** Próbne wywołanie operacji, tak samo jak zrobi to agent. Argumenty z formularza albo jako JSON. */
export function OperationTryPage() {
  const t = useT();
  const { serviceId = "", operation = "" } = useParams();
  const [svc, setSvc] = useState<ServiceItem | null>(null);
  const [mode, setMode] = useState<Mode>("form");
  const [values, setValues] = useState<Record<string, string>>({});
  const [args, setArgs] = useState("{}");
  const [result, setResult] = useState<string | null>(null);
  const [errors, setErrors] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [environment, setEnvironment] = useState("");
  useEffect(() => {
    api<ServiceItem>(`/services/${serviceId}`).then(setSvc, (e: unknown) => setErrors([humanMessage(e)]));
  }, [serviceId]);
  const op = svc?.operations?.find((o) => o.name === operation);
  const shownService = useLocalized(svc ? `service:${svc.id}:name` : null, svc?.name ?? "…");
  const shownTitle = useLocalized(svc ? `service:${svc.id}:op:${operation}:title` : null, op?.title ?? operation);
  const fields = useMemo(() => tryFields(op?.input_schema), [op]);
  const back = `/config/services/${serviceId}`;
  const setValue = (key: string, v: string) => setValues((all) => ({ ...all, [key]: v }));

  const formArgs = (): Record<string, unknown> | null => {
    const missing = fields.find((f) => f.required && f.kind !== "boolean" && !(values[f.key] ?? "").trim());
    if (missing) {
      setErrors([t("svc.try.missing", { name: missing.name })]);
      return null;
    }
    try {
      return buildArgs(fields, values);
    } catch (e) {
      setErrors([t("svc.try.bad_field", { name: (e as Error).message })]);
      return null;
    }
  };

  const switchMode = (next: Mode) => {
    setErrors([]);
    if (next === "json") {
      try {
        setArgs(JSON.stringify(buildArgs(fields, values), null, 2));
      } catch (e) {
        setErrors([t("svc.try.bad_field", { name: (e as Error).message })]);
        return;
      }
    } else {
      try {
        const parsed: unknown = JSON.parse(args);
        setValues(valuesFromArgs(fields, parsed && typeof parsed === "object" ? (parsed as Record<string, unknown>) : {}));
      } catch {
        setErrors([t("svc.try.bad_json")]);
        return;
      }
    }
    setMode(next);
  };

  const run = async () => {
    setErrors([]);
    let parsed: unknown;
    if (mode === "form") {
      parsed = formArgs();
      if (!parsed) return;
    } else {
      try {
        parsed = JSON.parse(args);
      } catch {
        setErrors([t("svc.try.bad_json")]);
        return;
      }
    }
    setBusy(true);
    try {
      const r = await api<{ status: number; body: unknown }>(`/services/${serviceId}/operations/${operation}/call`, { method: "POST", body: { args: parsed, ...(environment ? { environment } : {}) } });
      setResult(`${r.status}\n${JSON.stringify(r.body, null, 2)}`);
    } catch (e) {
      setErrors([humanMessage(e)]);
    } finally {
      setBusy(false);
    }
  };

  const field = (f: TryField) => {
    const v = values[f.key] ?? "";
    const label = f.required ? `${f.name} *` : f.name;
    let input;
    if (f.kind === "boolean") input = <Switch label={f.name} checked={v === "true"} onChange={(on) => setValue(f.key, on ? "true" : "false")} />;
    else if (f.kind === "enum") input = <ChoiceField label={label} value={v || null} choices={f.options.map((o) => ({ value: o, label: o }))} onChange={(x) => setValue(f.key, x)} />;
    else if (f.kind === "json") input = <TextArea label={label} value={v} onChange={(x) => setValue(f.key, x)} rows={4} mono />;
    else input = <InputField label={f.name} required={f.required} type={f.kind === "text" ? "text" : "number"} step={f.kind === "integer" ? 1 : "any"} value={v} onChange={(x) => setValue(f.key, x)} />;
    return (
      <div key={f.key} className="space-y-1">
        {input}
        {f.description && f.description.trim().toLowerCase() !== f.name.toLowerCase() && <p className="text-xs text-muted">{f.description}</p>}
      </div>
    );
  };

  const active = ENVIRONMENTS.filter((e) => !!svc?.settings?.environments?.[e]?.base_url && svc.settings.environments[e].enabled !== false);
  const params = fields.filter((f) => !f.inBody);
  const body = fields.filter((f) => f.inBody);

  return (
    <FormPage
      title={shownTitle}
      crumbs={[
        { label: t("nav.services"), to: "/config/services" },
        { label: shownService, to: back },
      ]}
      cancelTo={back}
      onSubmit={run}
      submitLabel={t("svc.try.run")}
      busy={busy}
      errors={errors}
    >
      {active.length > 1 && !svc?.settings.mock && (
        <div className="flex flex-col gap-1">
          <span className="text-sm text-muted">{t("svc.call.environment")}</span>
          <Segmented<string>
            label={t("svc.call.environment")}
            value={environment}
            onChange={setEnvironment}
            options={[{ value: "", label: t("svc.call.environment.default") }, ...active.map((e) => ({ value: e as string, label: t(`svc.environment.${e}`) }))]}
          />
        </div>
      )}
      <Segmented
        label={t("svc.try.mode")}
        value={mode}
        onChange={switchMode}
        options={[
          { value: "form", label: t("svc.try.mode_form") },
          { value: "json", label: t("svc.try.mode_json") },
        ]}
      />
      {mode === "form" ? (
        <>
          {fields.length === 0 && <p className="text-sm text-muted">{t("svc.try.no_args")}</p>}
          {params.map(field)}
          {body.length > 0 && (
            <fieldset className="space-y-3">
              <legend className="mb-1 text-sm font-medium">{t("svc.try.body")}</legend>
              {body.map(field)}
            </fieldset>
          )}
        </>
      ) : (
        <>
          <TextArea label={t("svc.try.args")} value={args} onChange={setArgs} rows={8} mono />
          <details>
            <summary className="cursor-pointer text-sm text-muted">{t("svc.try.schema")}</summary>
            <pre className="mt-1 overflow-x-hidden whitespace-pre-wrap break-words rounded-md bg-raised p-2 font-mono text-xs">{JSON.stringify(op?.input_schema ?? {}, null, 2)}</pre>
          </details>
        </>
      )}
      {result && (
        <pre data-testid="call-result" aria-label={t("svc.try.result")} className="max-h-80 overflow-y-auto overflow-x-hidden whitespace-pre-wrap break-words rounded-md border border-border p-2 font-mono text-xs">
          {result}
        </pre>
      )}
    </FormPage>
  );
}
