// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Alert, Card, ConfirmDialog, FormPage, InputField, Switch, Editing } from "@/modules/design_system";
import { api, ApiError, humanMessage, type ApiIssue, type Page } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { CATALOG_BASE, PackageMark, type PackageItem } from "./McpCatalogPage";
import { CredentialPicker } from "./CredentialPicker";
import type { Credential } from "./credentialKinds";

interface PackageDetail extends PackageItem {
  min_version: string | null;
  source: { url?: string | null; checked_at?: string | null };
  config: { kind: "stdio" | "http"; command: string | null; args: string[]; url: string | null; env: { name: string; label: string; required: boolean }[] } | null;
  guide: {
    summary: string;
    steps: string[];
    credential_fields: { name: string; label: string; where: string }[];
    provider_setup: string | null;
    verification: string[];
    common_errors: string[];
  };
}

function List({ items }: { items: string[] }) {
  return (
    <ol className="list-decimal space-y-1.5 pl-5 text-sm">
      {items.map((x, i) => (
        <li key={i} className="break-words">
          {x}
        </li>
      ))}
    </ol>
  );
}

/**
 * Szczegóły i instalacja paczki MCP (podwidok `/config/mcp/catalog/:slug`): przewodnik, wymagane poświadczenie i zmienne,
 * zatwierdzenie polecenia stdio. Serwer powstaje dopiero po udanym wykryciu narzędzi, błąd zostaje w formularzu.
 */
export function McpPackagePage() {
  const t = useT();
  const navigate = useNavigate();
  const { slug = "" } = useParams();
  const [pkg, setPkg] = useState<PackageDetail | null>(null);
  const [creds, setCreds] = useState<Credential[]>([]);
  const [credId, setCredId] = useState<string | null>(null);
  const [env, setEnv] = useState<Record<string, string>>({});
  const [confirm, setConfirm] = useState(false);
  const [url, setUrl] = useState("");
  const [issues, setIssues] = useState<ApiIssue[]>([]);
  const [errors, setErrors] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [removing, setRemoving] = useState(false);

  const load = () =>
    api<PackageDetail>(`/mcp/packages/${slug}`).then(setPkg, (e: unknown) => setErrors([humanMessage(e)]));
  useEffect(() => {
    void load();
    api<Page<Credential>>("/credentials?limit=100").then((r) => setCreds(r.items), () => setCreds([]));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [slug]);

  const crumbs = [{ label: t("nav.mcp"), to: "/config/mcp" }, { label: t("mcpcat.title"), to: CATALOG_BASE }];
  if (!pkg) {
    return (
      <FormPage title={slug} crumbs={crumbs} cancelTo={CATALOG_BASE} onSubmit={() => undefined} errors={errors} submitLabel={t("mcpcat.install")}>
        <p className="text-sm text-muted">{errors.length === 0 ? t("common.loading") : ""}</p>
      </FormPage>
    );
  }
  const cfg = pkg.config;
  const issue = (path: string) => issues.find((i) => i.path === path)?.message;
  const custom = !cfg;
  const needsCredential = (custom || cfg?.kind === "http") && pkg.credential_kind !== "none";

  const submit = async () => {
    setBusy(true);
    setErrors([]);
    setIssues([]);
    try {
      await api(`/mcp/packages/${slug}/install`, { method: "POST", body: { env, credential_id: credId, confirm_commands: confirm, ...(custom ? { url } : {}) } });
      navigate("/config/mcp", { replace: true });
    } catch (e) {
      setIssues(e instanceof ApiError ? e.issues : []);
      setErrors([humanMessage(e)]);
    } finally {
      setBusy(false);
    }
  };

  const uninstall = async () => {
    try {
      await api(`/mcp/packages/${slug}/install`, { method: "DELETE" });
      setRemoving(false);
      await load();
    } catch (e) {
      setRemoving(false);
      setErrors([humanMessage(e)]);
    }
  };

  return (
    <FormPage
      title={pkg.name}
      crumbs={crumbs}
      cancelTo={CATALOG_BASE}
      onSubmit={submit}
      busy={busy}
      errors={errors}
      submitLabel={t("mcpcat.install")}
      extraActions={
        pkg.installed.length > 0 ? (
          <Editing><button type="button" onClick={() => setRemoving(true)} className="rounded-md px-3 py-1.5 text-sm text-danger hover:bg-raised">
            {t("mcpcat.uninstall")}
          </button></Editing>
        ) : undefined
      }
    >
      <div className="space-y-4">
        <div className="flex items-start gap-3">
          <PackageMark icon={pkg.icon} name={pkg.name} size={48} />
          <div className="min-w-0 text-sm">
            <p className="break-words text-muted">{pkg.description}</p>
            <p className="mt-1 text-xs text-muted">
              {[pkg.provider, pkg.group_label, pkg.credential_label, `v${pkg.version}`, cfg ? cfg.kind : null].filter(Boolean).join(" · ")}
            </p>
          </div>
        </div>
        {custom && <Alert>{t("mcpcat.not_ready")}</Alert>}
        {pkg.installed.length > 0 && (
          <p className="text-sm text-success" data-testid="mcp-pkg-installed">
            {t("mcpcat.installed_as")}{" "}
            {pkg.installed.map((x) => (
              <Link key={x.server_id} to={`/config/mcp/${x.server_id}`} className="link">
                {x.name} ({t("mcpcat.tools", { count: x.tools })})
              </Link>
            ))}
          </p>
        )}
        {
          <Card title={t("mcpcat.setup")}>
            <div className="space-y-3">
              {custom && <InputField label={`${t("mcpcat.url")} *`} value={url} onChange={setUrl} placeholder="https://" error={issue("url")} />}
              {needsCredential && <CredentialPicker label={t("mcpcat.credential")} value={credId} creds={creds} onChange={setCredId} error={issue("credential_id")} />}
              {cfg?.env.map((e) => (
                <InputField key={e.name} label={`${e.label}${e.required ? " *" : ""}`} type="password" autoComplete="off" value={env[e.name] ?? ""} onChange={(v) => setEnv({ ...env, [e.name]: v })} error={issue(`env.${e.name}`)} />
              ))}
              {cfg?.kind === "stdio" && (
                <div className="space-y-1">
                  <p className="text-sm font-medium">{t("mcpcat.command")}</p>
                  <p className="break-all rounded-md bg-raised px-2 py-1 font-mono text-xs" data-testid="mcp-pkg-command">
                    {[cfg.command, ...cfg.args].join(" ")}
                  </p>
                  <Switch label={t("mcpcat.confirm")} checked={confirm} onChange={setConfirm} />
                  {issue("confirm_commands") && <p className="text-xs text-danger">{issue("confirm_commands")}</p>}
                </div>
              )}
              {cfg?.kind === "http" && cfg.url && <p className="break-all font-mono text-xs text-muted">{cfg.url}</p>}
            </div>
          </Card>
        }
        <Card title={t("mcpcat.guide")}>
          <div className="space-y-3 text-sm">
            <p className="whitespace-pre-line break-words">{pkg.guide.summary}</p>
            {pkg.guide.steps.length > 0 && <List items={pkg.guide.steps} />}
            {pkg.guide.credential_fields.length > 0 && (
              <ul className="space-y-2">
                {pkg.guide.credential_fields.map((f) => (
                  <li key={f.name} className="break-words">
                    <p className="font-medium">{f.label}</p>
                    {f.where ? <p className="text-muted">{f.where}</p> : null}
                  </li>
                ))}
              </ul>
            )}
            {pkg.guide.provider_setup && (
              <a href={pkg.guide.provider_setup} target="_blank" rel="noreferrer noopener" className="link break-all">
                {pkg.guide.provider_setup}
              </a>
            )}
            {pkg.guide.verification.length > 0 && <List items={pkg.guide.verification} />}
            {pkg.guide.common_errors.length > 0 && (
              <ul className="list-disc space-y-1 pl-5 text-muted">
                {pkg.guide.common_errors.map((x, i) => (
                  <li key={i} className="break-words">
                    {x}
                  </li>
                ))}
              </ul>
            )}
            {pkg.min_version && <p className="text-xs text-muted">{t("mcpcat.min_version", { version: pkg.min_version })}</p>}
          </div>
        </Card>
      </div>
      <ConfirmDialog open={removing} onOpenChange={setRemoving} title={t("mcpcat.uninstall")} message={t("mcpcat.uninstall_confirm", { name: pkg.name })} confirmLabel={t("mcpcat.uninstall")} onConfirm={uninstall} />
    </FormPage>
  );
}
