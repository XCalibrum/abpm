// SPDX-License-Identifier: LicenseRef-ABPM
import { Play, Save } from "lucide-react";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Alert, Button, Card, Editing, Page as PageLayout, ProgressIndicator, Segmented } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useLocalized } from "@/shared/fieldTranslations";
import { useT } from "@/shared/i18n";
import { useConnectors, type QueryCheck, type QueryResult } from "./connectors";
import { matchParams } from "./QueryParams";
import type { ParamDraft } from "./paramDraft";
import { QueryEditor } from "./QueryEditor";
import { ResultTable } from "./ResultTable";
import { ENVIRONMENTS, type Operation, type ServiceItem } from "./servicesApi";
import { TryFields } from "./TryFields";
import { buildArgs, tryFields } from "./tryArgs";

/** Operacja z dowolnym zapytaniem: edytor, wartości parametrów, wynik w tabeli i zapis treści jako osobnej operacji. */
export function FreeQueryPage({ service, operation }: { service: ServiceItem; operation: Operation }) {
  const t = useT();
  const navigate = useNavigate();
  const connectors = useConnectors();
  const connector = connectors?.find((c) => c.id === service.settings.connector);
  const [text, setText] = useState("");
  const [found, setFound] = useState<QueryCheck | null>(null);
  const [params, setParams] = useState<ParamDraft[]>([]);
  const [values, setValues] = useState<Record<string, string>>({});
  const [environment, setEnvironment] = useState("");
  const [result, setResult] = useState<QueryResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const back = `/config/services/${service.id}`;
  const shownService = useLocalized(`service:${service.id}:name`, service.name);
  const shownTitle = useLocalized(`service:${service.id}:op:${operation.name}:title`, operation.title);

  useEffect(() => {
    if (found?.ok) setParams((old) => matchParams(found.params, old));
  }, [found]);

  if (!connectors) return <ProgressIndicator active />;
  const fields = tryFields({ type: "object", properties: Object.fromEntries(params.map((p) => [p.name, { type: "string" }])), required: params.map((p) => p.name) });
  const active = ENVIRONMENTS.filter((e) => !!service.settings.environments[e]?.base_url && service.settings.environments[e].enabled !== false);

  const run = async () => {
    setError(null);
    setBusy(true);
    try {
      // liczba wpisana w pole zostaje liczbą, bo bazy rozróżniają typy, a cudzysłów wymusza tekst
      const args = Object.fromEntries(Object.entries(buildArgs(fields, values)).map(([k, v]) => [k, typed(String(v))]));
      const r = await api<{ body: QueryResult }>(`/services/${service.id}/operations/${operation.name}/call`, { method: "POST", body: { args: { query: text, params: { ...Object.fromEntries(params.map((p) => [p.name, ""])), ...args } }, ...(environment ? { environment } : {}) } });
      setResult(r.body);
    } catch (e) {
      setResult(null);
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <PageLayout
      title={shownTitle}
      crumbs={[
        { label: t("nav.services"), to: "/config/services" },
        { label: shownService, to: back },
      ]}
      actions={
        <Editing>
          <Button disabled={!found?.ok} onClick={() => navigate(`${back}/operations/new`, { state: { query: text } })}>
            <Save size={14} aria-hidden />
            {t("svc.query.save_as")}
          </Button>
          <Button variant="primary" disabled={!found?.ok} busy={busy} onClick={() => void run()}>
            <Play size={14} aria-hidden />
            {t("svc.try.run")}
          </Button>
        </Editing>
      }
    >
      {active.length > 1 && !service.settings.mock && (
        <Segmented<string> label={t("svc.call.environment")} value={environment} onChange={setEnvironment} options={[{ value: "", label: t("svc.call.environment.default") }, ...active.map((e) => ({ value: e as string, label: t(`svc.environment.${e}`) }))]} />
      )}
      {!connector ? <Alert>{t("svc.connector.off")}</Alert> : <QueryEditor serviceId={service.id} connector={connector} value={text} onChange={setText} onChecked={setFound} environment={environment || undefined} />}
      {fields.length > 0 && (
        <Card title={t("svc.operation.params")} info={t("svc.query.values.info")} collapseKey="service.query.values">
          <TryFields fields={fields} values={values} onChange={(key, v) => setValues((all) => ({ ...all, [key]: v }))} />
        </Card>
      )}
      <ProgressIndicator active={busy} step={t("svc.query.running")} />
      {error && <Alert>{error}</Alert>}
      {result && <ResultTable result={result} />}
    </PageLayout>
  );
}

/** `12` to liczba, `"12"` to tekst. */
export function typed(value: string): string | number | boolean {
  if (/^-?(0|[1-9]\d{0,14})(\.\d+)?$/.test(value)) return Number(value);
  if (value === "true" || value === "false") return value === "true";
  return /^".*"$/s.test(value) ? value.slice(1, -1) : value;
}

