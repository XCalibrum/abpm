// SPDX-License-Identifier: LicenseRef-ABPM
import { CheckCircle2, Database, FileUp, Globe, Link2, Radio, TriangleAlert } from "lucide-react";
import { useRef, useState, type ReactNode } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { Button, Card, ChoiceList, FormErrorSummary, InputField, LinkButton, Page as PageLayout, Segmented, Switch, TextArea } from "@/modules/design_system";
import { AdvancedOnly } from "@/modules/shell";
import { api, ApiError, humanMessage, type ApiIssue, type Page } from "@/shared/api";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import { CredentialForm, emptyDraft, toPayload, type CredentialDraft } from "./CredentialForm";
import type { Credential } from "./credentialKinds";
import { useConnectors } from "./connectors";
import { hostOf, type DefinitionSource, type ImportPreview, type ServiceItem, type TestResult } from "./servicesApi";

type SourceMode = "url" | "file" | "text" | "manual" | "broker" | "system";
type CredMode = "none" | "existing" | "new";
const STEPS = ["svc.step.definition", "svc.step.credentials", "svc.step.test"] as const;

function Steps({ current, onGo }: { current: number; onGo?: (step: number) => void }) {
  const t = useT();
  return (
    <ol className="flex flex-wrap items-center gap-2 border-b border-border pb-3 text-xs">
      {STEPS.map((key, i) => (
        <li key={key} aria-current={i === current ? "step" : undefined} className={cn("flex items-center gap-1.5", i === current ? "font-semibold text-text" : "text-muted")}>
          {onGo && i < current ? (
            <button type="button" onClick={() => onGo(i)} className="flex items-center gap-1.5 rounded link focus-visible:outline focus-visible:outline-2 focus-visible:outline-accent">
              <span className="grid h-5 w-5 place-items-center rounded-full border border-accent">{i + 1}</span>
              {t(key)}
            </button>
          ) : (
            <>
              <span className={cn("grid h-5 w-5 place-items-center rounded-full border", i <= current ? "border-accent text-accent" : "border-border")}>{i + 1}</span>
              {t(key)}
            </>
          )}
          {i < STEPS.length - 1 && <span aria-hidden className="mx-1 text-border">—</span>}
        </li>
      ))}
    </ol>
  );
}

function isHttpUrl(value: string): boolean {
  try {
    const u = new URL(value.trim());
    return (u.protocol === "http:" || u.protocol === "https:") && u.hostname.length > 0;
  } catch {
    return false;
  }
}

function MethodBadge({ method }: { method: string }) {
  return <span className="inline-block w-14 shrink-0 rounded bg-raised px-1.5 py-0.5 text-center font-mono text-[10px] font-semibold text-muted">{method}</span>;
}

/** Kreator usługi (podwidok `/config/services/new`): skąd definicja → poświadczenia → test.
 * Reszta (adres, operacje) w widoku zaawansowanym. */
export function ServiceWizardPage() {
  const t = useT();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  // krok kreatora jest w adresie (?step=), więc „Wstecz” przeglądarki cofa o krok, a nie z całego kreatora
  const requested = Number(params.get("step") ?? 0);
  const [preview, setPreview] = useState<ImportPreview | null>(null);
  // bez danych z wcześniejszych kroków (np. po odświeżeniu strony) zaczynamy od początku
  const step = Number.isInteger(requested) && requested > 0 && requested <= 2 && preview ? requested : 0;
  const setStep = (n: number) =>
    setParams((current) => {
      const next = new URLSearchParams(current);
      if (n > 0) next.set("step", String(n));
      else next.delete("step");
      return next;
    });
  const [mode, setMode] = useState<SourceMode>("url");
  const [url, setUrl] = useState("");
  const [text, setText] = useState("");
  const [fileName, setFileName] = useState("");
  const [name, setName] = useState("");
  const [baseUrl, setBaseUrl] = useState("");
  const [disabled, setDisabled] = useState<Set<string>>(new Set());
  const [credMode, setCredMode] = useState<CredMode>("none");
  const [creds, setCreds] = useState<Credential[]>([]);
  const [credId, setCredId] = useState<string | null>(null);
  const [draft, setDraft] = useState<CredentialDraft>(emptyDraft());
  const [issues, setIssues] = useState<ApiIssue[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // nieudany podgląd definicji z adresu: błąd przy polu adresu do czasu zmiany adresu
  const [urlFail, setUrlFail] = useState<string | null>(null);
  const [service, setService] = useState<ServiceItem | null>(null);
  const [test, setTest] = useState<TestResult | null>(null);
  const connectors = useConnectors();
  const fileRef = useRef<HTMLInputElement>(null);
  const source = (): DefinitionSource | undefined =>
    mode === "manual" ? undefined : mode === "url" ? { url: url.trim() } : { text };

  const fail = (e: unknown) => {
    setIssues(e instanceof ApiError ? e.issues : []);
    setError(humanMessage(e));
  };

  const loadPreview = async () => {
    setBusy(true);
    setError(null);
    setUrlFail(null);
    try {
      const p =
        mode === "manual"
          ? {
              format: "manual" as const,
              title: name.trim(),
              base_url: baseUrl.trim(),
              operations: [],
              total: 0,
              skipped: [],
              truncated: false,
            }
          : await api<ImportPreview>("/services/import/preview", { method: "POST", body: source() });
      setPreview(p);
      if (mode !== "manual") {
        setName(p.title || hostOf(p.base_url));
        setBaseUrl(p.base_url);
      }
      const list = await api<Page<Credential>>("/credentials?limit=100");
      setCreds(list.items);
      setDraft(emptyDraft("api_key", p.title || hostOf(p.base_url)));
      setStep(1);
    } catch (e) {
      if (mode === "url") setUrlFail(humanMessage(e));
      else fail(e);
    } finally {
      setBusy(false);
    }
  };

  const runTest = async (svc: ServiceItem) => {
    setTest(null);
    setTest(await api<TestResult>(`/services/${svc.id}/test`, { method: "POST" }));
  };

  const saveAndTest = async () => {
    setBusy(true);
    setError(null);
    setIssues([]);
    try {
      let cred: string | null = credMode === "existing" ? credId : null;
      if (credMode === "new") {
        const { secret, meta } = toPayload(draft);
        const created = await api<Credential>("/credentials", { method: "POST", body: { name: draft.name, kind: draft.kind, secret, meta } });
        cred = created.id;
        setCreds((c) => [...c, created]);
        setCredMode("existing");
        setCredId(created.id);
      }
      let svc = service;
      if (svc === null) {
        svc = await api<ServiceItem>("/services", {
          method: "POST",
          body: {
            ...(source() ? { source: source() } : {}),
            name,
            base_url: baseUrl || null,
            credential_id: cred,
            disabled: [...disabled],
            settings: {
              active_environment: "test",
              environments: {
                test: { base_url: baseUrl || null, credential_id: cred },
                production: { base_url: null, credential_id: null },
              },
            },
          },
        });
        const folder = params.get("folder");
        if (folder) svc = await api<ServiceItem>(`/services/${svc.id}/meta`, { method: "PATCH", body: { folder_id: folder } });
        setService(svc);
      } else {
        svc = await api<ServiceItem>(`/services/${svc.id}`, { method: "PATCH", body: { credential_id: cred } });
        setService(svc);
      }
      setStep(2);
      await runTest(svc);
    } catch (e) {
      fail(e);
    } finally {
      setBusy(false);
    }
  };

  const readFile = (file: File | undefined) => {
    if (!file) return;
    setFileName(file.name);
    void file.text().then(setText);
  };

  const finish = () => navigate(service ? `/config/services/${service.id}` : "/config/services", { replace: true });

  const toggleOp = (op: string, on: boolean) =>
    setDisabled((prev) => {
      const next = new Set(prev);
      if (on) next.delete(op);
      else next.add(op);
      return next;
    });

  const baseUrlError = baseUrl.trim() && !isHttpUrl(baseUrl) ? t("svc.base_url.invalid") : undefined;
  const urlError = url.trim() && !isHttpUrl(url) ? t("svc.base_url.invalid") : undefined;
  const canPreview =
    mode === "url"
      ? isHttpUrl(url)
      : mode === "manual"
        ? name.trim().length > 0 && isHttpUrl(baseUrl)
        : text.trim().length > 0;
  const needsBaseUrl = preview !== null && !preview.base_url;

  let body: ReactNode;
  if (step === 0) {
    body = (
      <div className="space-y-3">
        <Segmented<SourceMode>
          label={t("svc.source")}
          value={mode}
          // kolejka albo temat to osobny formularz (adres brokera, TLS, poświadczenie)
          onChange={(m) => (m === "broker" ? navigate("/config/services/new-broker") : m === "system" ? navigate(`/config/services/new-system${params.get("folder") ? `?folder=${params.get("folder")}` : ""}`) : setMode(m))}
          options={[
            { value: "url", label: t("svc.source.url"), icon: Link2 },
            { value: "file", label: t("svc.source.file"), icon: FileUp },
            { value: "text", label: t("svc.source.text") },
            { value: "manual", label: t("svc.source.manual"), icon: Globe },
            { value: "broker", label: t("svc.source.broker"), icon: Radio },
            // systemy dają dodatki, bez włączonego systemu nie ma czego wybrać
            ...(connectors?.length ? [{ value: "system" as const, label: t("svc.source.system"), icon: Database }] : []),
          ]}
        />
        {mode === "url" && <InputField label={t("svc.definition_url")} type="url" value={url} onChange={(v) => { setUrl(v); setUrlFail(null); }} placeholder="https://…/openapi.json" error={urlError ?? urlFail} />}
        {mode === "manual" && (
          <>
            <InputField label={t("svc.name")} value={name} onChange={setName} required />
            <InputField label={t("svc.base_url")} type="url" value={baseUrl} onChange={setBaseUrl} placeholder="https://api.example.com" required error={baseUrlError ?? issues.find((i) => i.path === "base_url")?.message} />
          </>
        )}
        {mode === "file" && (
          <div className="flex flex-wrap items-center gap-3">
            <input ref={fileRef} type="file" accept=".json,.yaml,.yml,.wsdl,.xml" className="sr-only" aria-label={t("svc.choose_file")} onChange={(e) => readFile(e.target.files?.[0])} />
            <Button onClick={() => fileRef.current?.click()}>
              <FileUp size={14} aria-hidden />
              {t("svc.choose_file")}
            </Button>
            {fileName && <span className="text-sm text-muted">{fileName}</span>}
          </div>
        )}
        {mode === "text" && <TextArea label={t("svc.definition_text")} value={text} onChange={setText} rows={10} mono />}
      </div>
    );
  } else if (step === 1 && preview) {
    body = (
      <div className="space-y-4">
        {mode !== "manual" && (
          <>
            <p className="text-sm">{t("svc.found", { count: preview.operations.length, title: preview.title || hostOf(preview.base_url) })}</p>
            <InputField label={t("svc.name")} value={name} onChange={setName} required error={issues.find((i) => i.path === "name")?.message} />
            {needsBaseUrl && <InputField label={t("svc.base_url")} type="url" value={baseUrl} onChange={setBaseUrl} required error={baseUrlError ?? issues.find((i) => i.path === "base_url")?.message} />}
            <AdvancedOnly>
              {!needsBaseUrl && <InputField label={t("svc.base_url")} type="url" value={baseUrl} onChange={setBaseUrl} error={baseUrlError} />}
              <ul aria-label={t("svc.operations")} className="max-h-56 divide-y divide-border overflow-y-auto overflow-x-hidden rounded-md border border-border">
                {preview.operations.map((op) => (
                  <li key={op.name} className="flex items-center gap-2 px-3 py-1.5 text-sm">
                    <MethodBadge method={op.method} />
                    <span className="min-w-0 flex-1 truncate">{op.title}</span>
                    <Switch checked={!disabled.has(op.name)} onChange={(on) => toggleOp(op.name, on)} label={t("svc.op_toggle", { name: op.title })} className="[&>label]:sr-only" />
                  </li>
                ))}
              </ul>
            </AdvancedOnly>
          </>
        )}
        <div className="space-y-3">
          <span className="text-sm text-muted">{t("svc.step.credentials")}</span>
          <Segmented<CredMode>
            label={t("svc.step.credentials")}
            value={credMode}
            onChange={setCredMode}
            options={[
              { value: "none", label: t("svc.cred.none") },
              ...(creds.length ? [{ value: "existing" as const, label: t("svc.cred.existing") }] : []),
              { value: "new", label: t("svc.cred.new") },
            ]}
          />
          {credMode === "existing" && (
            <ChoiceList label={t("svc.cred.existing")} value={credId} onChange={setCredId} choices={creds.map((c) => ({ value: c.id, label: c.name, detail: t(`cred.kind.${c.kind}`) }))} />
          )}
          {credMode === "new" && <CredentialForm draft={draft} onChange={setDraft} issues={issues} />}
        </div>
      </div>
    );
  } else {
    body = (
      <div className="space-y-3" aria-live="polite">
        {!test && <p className="text-sm text-muted">{t("svc.testing")}</p>}
        {test?.ok && (
          <p className="flex items-center gap-2 text-sm" data-testid="test-result">
            <CheckCircle2 size={16} className="text-success" aria-hidden />
            {test.message}
          </p>
        )}
        {test && !test.ok && (
          <p className="flex items-start gap-2 text-sm text-warning" data-testid="test-result">
            <TriangleAlert size={16} className="mt-0.5 shrink-0" aria-hidden />
            {test.message}
          </p>
        )}
        {service && <p className="text-sm text-muted">{t("svc.saved", { name: service.name, count: service.enabled_count })}</p>}
      </div>
    );
  }

  const footer =
    step === 0 ? (
      <>
        <LinkButton to="/config/services" variant="ghost">
          {t("common.cancel")}
        </LinkButton>
        <Button variant="primary" busy={busy} disabled={!canPreview} onClick={() => void loadPreview()}>
          {t("common.next")}
        </Button>
      </>
    ) : step === 1 ? (
      <>
        {!service && <Button onClick={() => setStep(0)}>{t("common.back")}</Button>}
        <Button variant="primary" busy={busy} disabled={(credMode === "existing" && !credId) || !isHttpUrl(baseUrl)} onClick={() => void saveAndTest()}>
          {t("svc.save_and_test")}
        </Button>
      </>
    ) : (
      <>
        {test && !test.ok && <Button onClick={() => setStep(1)}>{t("svc.change_credentials")}</Button>}
        <Button variant="primary" onClick={finish}>
          {t("common.done")}
        </Button>
      </>
    );

  return (
    <PageLayout title={t("svc.add")} crumbs={[{ label: t("nav.services"), to: "/config/services" }]} actions={footer}>
      {error && <FormErrorSummary messages={[error]} />}
      <Card>
        <Steps current={step} onGo={service ? undefined : setStep} />
        {body}
      </Card>
    </PageLayout>
  );
}
