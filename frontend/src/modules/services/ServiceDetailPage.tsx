// SPDX-License-Identifier: LicenseRef-ABPM
import { textField, useAssistantForm } from "@/shared/assistantForm";
import { Boxes, CheckCircle2, ListChecks, Pencil, Play, Plug, Plus, RefreshCw, Trash2, TriangleAlert } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { useLocalized } from "@/shared/fieldTranslations";
import { LocalizedText } from "@/shared/LocalizedText";
import { Alert, AuditCard, Button, Card, ConfirmDialog, ExportLink, LinkButton, Page as PageLayout, Segmented, Switch, TextField, IconField, TileIcon, Editing } from "@/modules/design_system";
import { AdvancedOnly, useAdvancedView } from "@/modules/shell";
import { api, ApiError, humanMessage, type ApiIssue, type Page } from "@/shared/api";
import { useLocale, useT } from "@/shared/i18n";
import { BrokerDestinationField, BrokerSettingsCard, isBroker } from "./BrokerPages";
import { CredentialPicker } from "./CredentialPicker";
import { ConnectorFields } from "./ConnectorFields";
import { isComplete, isConnector, queryBadge, say, useConnectors, withDefaults, type Connector, type Options } from "./connectors";
import { HeadersField } from "./HeadersField";
import { canHaveInterface, useObjectMethods, type ObjectInterface } from "./interfaces";
import { ObjectInterfaceDialog } from "./ObjectInterfaceDialog";
import { ObjectInterfaces } from "./ObjectInterfaces";
import type { Credential } from "./credentialKinds";
import { ENVIRONMENTS, type Environment, type ServiceItem, type ServiceSettings, type TestResult } from "./servicesApi";

type Mode = "local" | Environment;

function CheckResult({ result, testId }: { result: TestResult | "busy" | undefined; testId: string }) {
  if (!result || result === "busy") return null;
  return (
    <p className={`flex items-center gap-2 text-sm ${result.ok ? "" : "text-warning"}`} data-testid={testId}>
      {result.ok ? <CheckCircle2 size={16} className="text-success" aria-hidden /> : <TriangleAlert size={16} aria-hidden />}
      {result.message}
    </p>
  );
}

/** Pola połączenia środowiska. Zapis następuje dopiero, gdy są wszystkie wymagane, więc niepełne zostają w polach. */
function EnvironmentOptions({ connector, saved, onSave, errorAt }: { connector: Connector; saved: Options; onSave: (next: Options) => void; errorAt: (key: string) => string | null }) {
  const t = useT();
  const key = JSON.stringify(saved);
  const [draft, setDraft] = useState<Options>(() => withDefaults(connector.fields, saved));
  useEffect(() => setDraft(withDefaults(connector.fields, JSON.parse(key) as Options)), [connector, key]);
  const empty = !Object.keys(saved).length && connector.fields.every((f) => draft[f.key] === undefined || draft[f.key] === "" || draft[f.key] === f.default);
  const commit = (next: Options) => {
    if (JSON.stringify(next) === JSON.stringify(withDefaults(connector.fields, saved))) return;
    if (isComplete(connector.fields, next)) onSave(next);
  };
  return (
    <>
      <ConnectorFields fields={connector.fields} value={draft} onChange={setDraft} onCommit={commit} errorAt={errorAt} />
      {!empty && !isComplete(connector.fields, draft) && <p className="text-xs text-warning">{t("svc.connector.incomplete")}</p>}
    </>
  );
}

export function ServiceDetailPage() {
  const t = useT();
  const locale = useLocale();
  const connectors = useConnectors();
  const { serviceId = "" } = useParams();
  const navigate = useNavigate();
  const { advanced } = useAdvancedView();
  const [svc, setSvc] = useState<ServiceItem | null>(null);
  const shownName = useLocalized(svc ? `service:${svc.id}:name` : null, svc?.name ?? "");
  const [creds, setCreds] = useState<Credential[]>([]);
  const [error, setError] = useState<string | null>(null);
  // błędy walidacji z serwera przy konkretnych polach (ścieżka pola → komunikat)
  const [issues, setIssues] = useState<ApiIssue[]>([]);
  const [test, setTest] = useState<TestResult | null>(null);
  const [testing, setTesting] = useState(false);
  const [checks, setChecks] = useState<Partial<Record<Environment, TestResult | "busy">>>({});
  const [deleting, setDeleting] = useState(false);
  const methods = useObjectMethods();
  /** okno interfejsu: `null` zamknięte, `new` nowy */
  const [iface, setIface] = useState<ObjectInterface | "new" | null>(null);
  // środowisko wybrane w przełączniku, któremu brakuje adresu: widok przełącza się od razu, włączenie po wpisaniu adresu
  const [pendingEnv, setPendingEnv] = useState<Environment | null>(null);

  const load = useCallback(async () => {
    try {
      const [s, c] = await Promise.all([api<ServiceItem>(`/services/${serviceId}`), api<Page<Credential>>("/credentials?limit=100")]);
      setSvc(s);
      setCreds(c.items);
    } catch (e) {
      setError(humanMessage(e));
    }
  }, [serviceId]);
  useEffect(() => {
    void load();
  }, [load]);

  const patch = async (body: Record<string, unknown>) => {
    try {
      setSvc(await api<ServiceItem>(`/services/${serviceId}`, { method: "PATCH", body }));
      setError(null);
      setIssues([]);
    } catch (e) {
      setIssues(e instanceof ApiError ? e.issues : []);
      setError(humanMessage(e));
    }
  };

  const issueAt = (path: string) => issues.find((i) => i.path === path)?.message ?? null;
  // ekran zapisuje od razu, więc bez adresów, poświadczeń i przełączników bezpieczeństwa
  useAssistantForm(
    svc
      ? {
          saves: true,
          fields: [textField("name", t("svc.name"), svc.name, (name) => void patch({ name })), textField("timeout_seconds", t("svc.timeout"), String(svc.timeout_seconds), (v) => void patch({ timeout_seconds: Number.parseInt(v, 10) }), { type: "number" })],
        }
      : null,
  );

  const updateEnvironment = (environment: Environment, changes: { base_url?: string | null; options?: Options; credential_id?: string | null; enabled?: boolean }) => {
    if (!svc) return;
    const activate = pendingEnv === environment && (!!changes.base_url || !!changes.options);
    const current = svc.settings.environments[environment];
    // nowy adres włącza środowisko, usunięty wyłącza
    const toggled = "base_url" in changes && (!current?.base_url || !changes.base_url) ? { enabled: !!changes.base_url } : changes.options && !current?.base_url ? { enabled: true } : {};
    const settings: ServiceSettings = {
      ...svc.settings,
      ...(activate ? { mock: false, active_environment: environment } : {}),
      environments: {
        ...svc.settings.environments,
        [environment]: { ...current, ...toggled, ...changes },
      },
    };
    void patch({ settings }).then(() => {
      if (activate) setPendingEnv(null);
    });
  };

  const selectMode = (mode: Mode) => {
    if (!svc) return;
    if (mode !== "local" && !svc.settings.environments[mode]?.base_url) {
      setPendingEnv(mode);
      setError(null);
      return;
    }
    setPendingEnv(null);
    if (mode === "local") {
      void patch({ settings: { ...svc.settings, mock: true } });
      return;
    }
    const config = svc.settings.environments[mode];
    const environments = config.enabled === false ? { ...svc.settings.environments, [mode]: { ...config, enabled: true } } : svc.settings.environments;
    void patch({ settings: { ...svc.settings, mock: false, active_environment: mode, environments } });
  };

  const runTest = async () => {
    setTesting(true);
    try {
      setTest(await api<TestResult>(`/services/${serviceId}/test`, { method: "POST" }));
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setTesting(false);
    }
  };

  const check = async (environment: Environment) => {
    setChecks((all) => ({ ...all, [environment]: "busy" }));
    try {
      const result = await api<TestResult>(`/services/${serviceId}/test?environment=${environment}`, { method: "POST" });
      setChecks((all) => ({ ...all, [environment]: result }));
    } catch (e) {
      setChecks((all) => ({ ...all, [environment]: undefined }));
      setError(humanMessage(e));
    }
  };

  const remove = async () => {
    try {
      await api(`/services/${serviceId}`, { method: "DELETE" });
      navigate("/config/services", { replace: true });
    } catch (e) {
      setError(humanMessage(e));
      setDeleting(false);
    }
  };

  if (!svc) return error ? <Alert>{error}</Alert> : null;
  const activeEnvironment = svc.settings.active_environment;
  const system = isConnector(svc);
  const connector = connectors?.find((c) => c.id === svc.settings.connector);
  const mode: Mode = pendingEnv ?? (svc.settings.mock ? "local" : activeEnvironment);

  return (
    <PageLayout
      comments={{ kind: "service", id: svc.id }}
      title={shownName}
      crumbs={[{ label: t("nav.services"), to: "/config/services" }]}
      actions={
        <>
          <ExportLink kind="service" id={svc.id} name={svc.name} />
          <Editing><Button variant="ghost" aria-label={t("svc.delete")} onClick={() => setDeleting(true)}>
            <Trash2 size={14} aria-hidden />
          </Button></Editing>
          <Editing><Button variant="primary" onClick={() => void runTest()} busy={testing}>
            <RefreshCw size={14} aria-hidden />
            {t("svc.test_environment", { environment: t(`svc.environment.${mode}`) })}
          </Button></Editing>
        </>
      }
    >
      {error && <Alert>{error}</Alert>}
      <CheckResult result={test ?? undefined} testId="test-result" />

      <div className="space-y-4">
        <Card title={t("cred.section.basics")} collapseKey="service.basics">
          <TextField label={t("svc.name")} translateRef={`service:${svc.id}:name`} value={svc.name} error={issueAt("name")} onCommit={(name) => void patch({ name })} />
          <IconField owner={{ kind: "service", id: serviceId }} fallback={<TileIcon icon={Plug} />} />
        </Card>
        <Card title={t("cred.section.config")} icon={Plug} collapseKey="service.config">
          {system && connectors && (connector ? <p className="text-sm text-muted">{say(connector.label, locale)}</p> : <Alert>{t("svc.connector.off")}</Alert>)}
          {isBroker(svc) && <BrokerDestinationField svc={svc} onSaved={() => void load()} onError={setError} />}
          <Card title={t("svc.environments")} collapseKey="service.environments" summary={t(`svc.environment.${mode}`)}>
            <div className="flex flex-col gap-1">
              <span className="text-sm text-muted">{t("svc.environment.active")}</span>
              <Segmented<Mode>
                label={t("svc.environment.active")}
                value={mode}
                onChange={selectMode}
                options={[
                  ...(advanced || mode === "local" ? [{ value: "local" as const, label: t("svc.environment.local") }] : []),
                  ...ENVIRONMENTS.map((value) => ({ value, label: t(`svc.environment.${value}`) })),
                ]}
              />
            </div>
            {mode === "local" && (
              <p className="text-sm text-muted" data-testid="mock-badge">
                {t("svc.mock.hint")}
              </p>
            )}
            {ENVIRONMENTS.map((environmentName) => {
              const config = svc.settings.environments[environmentName] ?? { base_url: null, credential_id: null };
              const label = t(`svc.environment.${environmentName}`);
              const enabled = !!config.base_url && config.enabled !== false;
              const isDefault = environmentName === activeEnvironment;
              return (
                <Card
                  key={environmentName}
                  title={label}
                  collapseKey={`service.environment.${environmentName}`}
                  summary={(config.base_url ?? "").replace(/^kafka:\/\//, "")}
                  actions={environmentName === mode ? <span className="text-xs text-accent">{t("svc.environment.active_tag")}</span> : !enabled && <span className="text-xs text-muted">{t("svc.environment.off_tag")}</span>}
                  className="bg-bg"
                  invalid={pendingEnv === environmentName && !config.base_url ? [t(system ? "svc.connector.incomplete" : "svc.environment.url_required")] : undefined}
                >
                  <Switch
                    checked={enabled}
                    disabled={!config.base_url || isDefault}
                    onChange={(on) => updateEnvironment(environmentName, { enabled: on })}
                    label={t("svc.environment.enabled", { environment: label })}
                    info={t("svc.environment.enabled.info")}
                  />
                  {system ? (
                    connector && <EnvironmentOptions connector={connector} saved={config.options ?? {}} onSave={(options) => updateEnvironment(environmentName, { options })} errorAt={(key) => issueAt(`settings.environments.${environmentName}.options.${key}`)} />
                  ) : (
                  <TextField
                    label={t(isBroker(svc) ? `svc.broker.address_env.${svc.format}` : "svc.environment.base_url", { environment: label })}
                    value={(config.base_url ?? "").replace(/^kafka:\/\//, "")}
                    error={issueAt(`settings.environments.${environmentName}.base_url`)}
                    onCommit={(value) => updateEnvironment(environmentName, { base_url: value.trim() || null })}
                  />
                  )}
                  <CredentialPicker
                    label={t("svc.environment.credential", { environment: label })}
                    value={config.credential_id ?? null}
                    creds={creds}
                    kinds={connector?.credentials}
                    error={issueAt(`settings.environments.${environmentName}.credential_id`)}
                    onChange={(credential_id) => updateEnvironment(environmentName, { credential_id })}
                  />
                  {config.base_url && (
                    <div className="flex flex-wrap items-center gap-3">
                      <Editing><Button onClick={() => void check(environmentName)} busy={checks[environmentName] === "busy"}>
                        <RefreshCw size={14} aria-hidden />
                        {t("svc.environment.check", { environment: label })}
                      </Button></Editing>
                      <CheckResult result={checks[environmentName]} testId={`test-result-${environmentName}`} />
                    </div>
                  )}
                </Card>
              );
            })}
          </Card>
          {!isBroker(svc) && !system && <HeadersField value={svc.settings.headers ?? {}} collapseKey="service.headers" error={issueAt("settings.headers")} onChange={(headers) => void patch({ settings: { ...svc.settings, headers } })} />}
          <AdvancedOnly>
            <Switch checked={svc.settings.external_data === true} onChange={(external_data) => void patch({ settings: { ...svc.settings, external_data } })} label={t("svc.external_data")} info={t("svc.external_data.info")} />
            <TextField type="number" label={t("svc.timeout")} value={String(svc.timeout_seconds)} error={issueAt("timeout_seconds")} onCommit={(v) => void patch({ timeout_seconds: Number.parseInt(v, 10) })} />
          </AdvancedOnly>
        </Card>
        {isBroker(svc) && <BrokerSettingsCard svc={svc} onSave={(broker) => void patch({ settings: { ...svc.settings, broker } })} />}

        <Card
          title={t("svc.operations")}
          icon={ListChecks}
          collapseKey="service.operations"
          flush
          actions={
            <>
              {!!methods?.length && canHaveInterface(svc) && (svc.operations ?? []).length > 0 && (
                <Editing><Button variant="ghost" onClick={() => setIface("new")}>
                  <Boxes size={14} aria-hidden />
                  {t("svc.iface.title")}
                </Button></Editing>
              )}
              <Editing><LinkButton variant="ghost" to={`/config/services/${svc.id}/operations/new`}>
                <Plus size={14} aria-hidden />
                {t(system ? "svc.query.add" : isBroker(svc) ? "svc.broker.operation_add" : "svc.operation.add")}
              </LinkButton></Editing>
            </>
          }
        >
          <ul className="divide-y divide-border">
            {(svc.operations ?? []).map((op) => (
              <li key={op.name} className="flex items-center gap-3 px-4 py-2">
                <span className="inline-block w-14 shrink-0 rounded bg-raised px-1.5 py-0.5 text-center font-mono text-[10px] font-semibold text-muted">{op.protocol === "kafka" || op.protocol === "amqp" ? t(`svc.broker.badge.${op.protocol}`) : op.query ? t(queryBadge(op)) : op.method}</span>
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm"><LocalizedText refKey={`service:${svc.id}:op:${op.name}:title`} fallback={op.title} /></p>
                  {op.query ? (
                    <p className="truncate font-mono text-xs text-muted" title={op.query.text || op.description}>{op.query.text.replace(/\s+/g, " ") || t(op.query.mode === "catalog" ? "svc.about.catalog_short" : "svc.about.free_short")}</p>
                  ) : op.broker ? (
                    <p className="truncate font-mono text-xs text-muted">{op.broker.topic || [op.broker.exchange || t("svc.broker.exchange_default"), op.broker.routing_key].filter(Boolean).join(" → ")}</p>
                  ) : (
                    <AdvancedOnly inline>
                      <p className="truncate font-mono text-xs text-muted">{op.path || op.name}</p>
                    </AdvancedOnly>
                  )}
                </div>
                {svc.settings.mock && (op.mock_examples ?? []).length > 0 && (
                  <span className="shrink-0 rounded bg-warning/10 px-1.5 py-0.5 text-[10px] font-semibold text-warning">
                    {t("op.mock.badge", { name: svc.settings.mock_active?.[op.name] || t("op.mock.by_rule_short") })}
                  </span>
                )}
                {op.read_only && <span className="rounded bg-success/10 px-1.5 py-0.5 text-[10px] text-success">{t("svc.read_only")}</span>}
                <Editing><LinkButton variant="ghost" to={`/config/services/${svc.id}/operations/${op.name}/edit`} aria-label={t("svc.operation.edit", { name: op.title })}>
                  <Pencil size={14} aria-hidden />
                </LinkButton></Editing>
                {(system || advanced) && (
                  <Editing><LinkButton variant="ghost" to={`/config/services/${svc.id}/operations/${op.name}`} aria-label={t("svc.try", { name: op.title })}>
                    <Play size={14} aria-hidden />
                  </LinkButton></Editing>
                )}
                <Editing><Switch checked={op.enabled} onChange={(on) => void patch({ operations: { [op.name]: { enabled: on } } })} label={t("svc.op_toggle", { name: op.title })} className="[&>label]:sr-only" /></Editing>
              </li>
            ))}
          </ul>
          <ObjectInterfaces svc={svc} methods={methods ?? []} onEdit={setIface} onSaved={() => void load()} />
        </Card>
        {iface && methods && <ObjectInterfaceDialog svc={svc} methods={methods} edited={iface === "new" ? null : iface} onClose={() => setIface(null)} onSaved={setSvc} />}
        <AuditCard audit={svc} />
      </div>

      <ConfirmDialog
        open={deleting}
        onOpenChange={setDeleting}
        title={t("svc.delete_title")}
        message={t("svc.delete_confirm", { name: svc.name })}
        confirmLabel={t("common.delete")}
        onConfirm={remove}
      />
    </PageLayout>
  );
}
