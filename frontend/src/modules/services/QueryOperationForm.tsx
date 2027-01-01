// SPDX-License-Identifier: LicenseRef-ABPM
import { Play, Trash2 } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { Alert, Button, Card, ConfirmDialog, Editing, FormPage, InputField, LinkButton, ProgressIndicator, Switch, TextArea } from "@/modules/design_system";
import { api, ApiError, humanMessage } from "@/shared/api";
import { flagField, textField, useAssistantForm } from "@/shared/assistantForm";
import { useLocalized } from "@/shared/fieldTranslations";
import { useT } from "@/shared/i18n";
import { ControlArgsField } from "./ControlArgsField";
import { useConnectors, type QueryCheck, type QueryResult } from "./connectors";
import { EffectClassField } from "./EffectClassField";
import { FreshField } from "./FreshField";
import { HoldField, holdMinutes } from "./HoldField";
import { matchParams, QueryParamsFields } from "./QueryParams";
import { paramBody, paramDraft, type ParamDraft } from "./paramDraft";
import { OperationAbout } from "./OperationAbout";
import { QueryEditor } from "./QueryEditor";
import { ResultTable } from "./ResultTable";
import { slugifyOperation } from "./ServiceOperationFormPage";
import type { EffectClass, ServiceItem } from "./servicesApi";
import { TryFields } from "./TryFields";
import { buildArgs, tryFields } from "./tryArgs";

/** Zapisane zapytanie usługi systemu z dodatku, czyli narzędzie agenta i pozycja biblioteki zapytań. Treść pisze się
 *  w edytorze, parametry biorą się z treści, a odczyt można wypróbować przed zapisem. */
export function QueryOperationForm({ service, operation }: { service: ServiceItem; operation: string | null }) {
  const t = useT();
  const navigate = useNavigate();
  const given = useLocation().state as { query?: string } | null;
  const connectors = useConnectors();
  const connector = connectors?.find((c) => c.id === service.settings.connector);
  const existing = service.operations?.find((o) => o.name === operation);
  const mode = existing?.query?.mode ?? "saved";
  const saved = mode === "saved";
  const [identifier, setIdentifier] = useState("");
  const [title, setTitle] = useState(existing?.title ?? "");
  const [description, setDescription] = useState(existing?.description ?? "");
  const [text, setText] = useState(existing?.query?.text ?? given?.query ?? "");
  const [maxRows, setMaxRows] = useState(String(existing?.query?.max_rows ?? 200));
  const [params, setParams] = useState<ParamDraft[]>(() => (existing?.params ?? []).map(paramDraft));
  const [found, setFound] = useState<QueryCheck | null>(null);
  const [effectClass, setEffectClass] = useState<EffectClass>(existing?.effect_class ?? "unknown");
  const [hold, setHold] = useState(existing?.hold_minutes ? String(existing.hold_minutes) : "");
  const [fresh, setFresh] = useState(existing?.fresh_seconds ? String(existing.fresh_seconds) : "");
  const [enabled, setEnabled] = useState(existing?.enabled ?? true);
  const [control, setControl] = useState<Record<string, boolean>>(existing?.control ?? {});
  const [errors, setErrors] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const readOnly = saved ? (found?.ok ? found.read_only : (existing?.read_only ?? true)) : (existing?.read_only ?? true);
  const back = `/config/services/${service.id}`;
  const shownService = useLocalized(`service:${service.id}:name`, service.name);

  useEffect(() => {
    if (found?.ok) setParams((old) => matchParams(found.params, old));
  }, [found]);

  const submit = async () => {
    const name = operation ?? (identifier.trim() || slugifyOperation(title));
    if (!name) {
      setErrors([t("svc.operation.identifier_hint")]);
      return false;
    }
    setBusy(true);
    setErrors([]);
    try {
      const body = {
        title,
        description,
        protocol: "query",
        query: { mode, text: saved ? text : "", max_rows: Number(maxRows) || 200 },
        params: saved ? params.map(paramBody) : [],
        read_only: readOnly,
        effect_class: readOnly ? "unknown" : effectClass,
        hold_minutes: holdMinutes(hold, effectClass, readOnly),
        fresh_seconds: readOnly ? Number(fresh) || 0 : 0,
        enabled,
        control,
        mock_examples: existing?.mock_examples ?? [],
      };
      if (operation) await api(`/services/${service.id}/operations/${operation}`, { method: "PUT", body });
      else {
        await api(`/services/${service.id}/operations`, { method: "POST", body: { name, operation: body } });
        navigate(back, { replace: true });
      }
      return true;
    } catch (e) {
      setErrors(e instanceof ApiError && e.issues.length ? e.issues.map((i) => i.message) : [humanMessage(e)]);
      return false;
    } finally {
      setBusy(false);
    }
  };

  const remove = async () => {
    try {
      await api(`/services/${service.id}/operations/${operation}`, { method: "DELETE" });
      navigate(back, { replace: true });
    } catch (e) {
      setErrors([humanMessage(e)]);
      setDeleting(false);
    }
  };

  useAssistantForm(
    connectors
      ? {
          saves: !!operation,
          fields: [
            flagField("enabled", t("svc.operation.enabled"), enabled, setEnabled),
            !operation && textField("identifier", t("svc.operation.identifier"), identifier, setIdentifier),
            textField("title", t("svc.operation.title"), title, setTitle, { required: true }),
            textField("description", t("svc.operation.description"), description, setDescription),
            saved && !!connector && textField("text", t("svc.query.text"), text, setText),
            textField("max_rows", t("svc.query.max_rows"), maxRows, setMaxRows, { type: "number" }),
          ],
        }
      : null,
  );
  if (!connectors) return <ProgressIndicator active />;
  // sam zapis treści w trakcie pisania nie ma sensu, dopóki ma błędy
  const ready = !saved || found?.ok === true;
  return (
    <FormPage
      title={operation ? title || operation : t("svc.query.add")}
      crumbs={[
        { label: t("nav.services"), to: "/config/services" },
        { label: shownService, to: back },
      ]}
      cancelTo={back}
      onSubmit={submit}
      autoSave={operation ? (ready ? [title, description, text, maxRows, params, effectClass, hold, fresh, enabled, control] : null) : undefined}
      submitLabel={operation ? undefined : t("agent.create")}
      busy={busy}
      errors={errors}
      extraActions={
        operation && (
          <Editing>
            <LinkButton to={`${back}/operations/${operation}`}>
              <Play size={14} aria-hidden />
              {t("svc.try.open")}
            </LinkButton>
            <Button variant="ghost" aria-label={t("svc.operation.delete")} onClick={() => setDeleting(true)}>
              <Trash2 size={14} aria-hidden />
            </Button>
          </Editing>
        )
      }
    >
      <Switch checked={enabled} onChange={setEnabled} label={t("svc.operation.enabled")} />
      <Card title={t("cred.section.basics")} collapseKey="service.operation.basics">
        {!operation && <InputField label={t("svc.operation.identifier")} value={identifier} onChange={setIdentifier} placeholder={slugifyOperation(title)} />}
        <InputField label={t("svc.operation.title")} translateRef={operation ? `service:${service.id}:op:${operation}:title` : undefined} value={title} onChange={setTitle} required />
        <TextArea label={t("svc.operation.description")} translateRef={operation ? `service:${service.id}:op:${operation}:description` : undefined} value={description} onChange={setDescription} rows={3} />
      </Card>

      {!saved && existing && <OperationAbout service={service} operation={existing} connector={connector} />}
      {saved && !connector && <Alert>{t("svc.connector.off")}</Alert>}
      {saved && connector && <QueryEditor serviceId={service.id} connector={connector} value={text} onChange={setText} onChecked={setFound} />}
      {saved && connector && params.length > 0 && (
        <Card title={t("svc.operation.params")} collapseKey="service.query.params" summary={params.map((p) => p.label || p.name).join(", ")}>
          <QueryParamsFields language={connector.language} params={params} onChange={setParams} />
        </Card>
      )}
      {saved && connector && <QueryTrial service={service} text={text} found={found} params={params} />}

      <Card title={t("svc.query.behaviour")} collapseKey="service.query.behaviour">
        <InputField type="number" min={1} max={10000} step={1} label={t("svc.query.max_rows")} value={maxRows} onChange={setMaxRows} />
        {readOnly ? <FreshField value={fresh} onChange={setFresh} serviceId={service.id} operation={operation} /> : <EffectClassField value={effectClass} onChange={setEffectClass} />}
        {!readOnly && effectClass === "irreversible" && <HoldField value={hold} onChange={setHold} />}
        {operation && <ControlArgsField args={existing?.control_args ?? []} value={control} onChange={setControl} />}
      </Card>

      <ConfirmDialog open={deleting} onOpenChange={setDeleting} title={t("svc.operation.delete_title")} message={t("svc.operation.delete_confirm", { name: title })} confirmLabel={t("common.delete")} onConfirm={remove} />
    </FormPage>
  );
}

/** Próba treści z edytora na aktywnym środowisku. Tylko odczyt: zmianę danych uruchamia się na zapisanej operacji. */
export function QueryTrial({ service, text, found, params, environment }: { service: ServiceItem; text: string; found: QueryCheck | null; params: ParamDraft[]; environment?: string }) {
  const t = useT();
  const [values, setValues] = useState<Record<string, string>>({});
  const [result, setResult] = useState<QueryResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [running, setRunning] = useState(false);
  const fields = useMemo(() => {
    const open = params.filter((p) => !p.fixed.trim());
    return tryFields({ type: "object", properties: Object.fromEntries(open.map((p) => [p.name, { type: p.type, description: p.label }])), required: open.filter((p) => p.required).map((p) => p.name) });
  }, [params]);

  const run = async () => {
    setError(null);
    let args: Record<string, unknown>;
    try {
      args = buildArgs(fields, values);
    } catch (e) {
      return setError(t("svc.try.bad_field", { name: (e as Error).message }));
    }
    const missing = fields.find((f) => f.required && !(f.key in args));
    if (missing) return setError(t("svc.try.missing", { name: missing.name }));
    const fixed = Object.fromEntries(params.filter((p) => p.fixed.trim()).map((p) => [p.name, paramBody(p).fixed]));
    const blank = Object.fromEntries(params.map((p) => [p.name, null]));
    setRunning(true);
    try {
      setResult(await api<QueryResult>(`/services/${service.id}/query`, { method: "POST", body: { text, params: { ...blank, ...args, ...fixed }, ...(environment ? { environment } : {}) } }));
    } catch (e) {
      setResult(null);
      setError(humanMessage(e));
    } finally {
      setRunning(false);
    }
  };

  const possible = found?.ok === true && found.read_only;
  return (
    <Card
      title={t("svc.query.trial")}
      info={t("svc.query.trial.info")}
      collapseKey="service.query.trial"
      actions={
        <Editing>
          <Button disabled={!possible} busy={running} onClick={() => void run()}>
            <Play size={14} aria-hidden />
            {t("svc.try.run")}
          </Button>
        </Editing>
      }
    >
      <TryFields fields={fields} values={values} onChange={(key, v) => setValues((all) => ({ ...all, [key]: v }))} />
      <ProgressIndicator active={running} step={t("svc.query.running")} />
      {error && <Alert>{error}</Alert>}
      {result && <ResultTable result={result} />}
    </Card>
  );
}
