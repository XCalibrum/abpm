// SPDX-License-Identifier: LicenseRef-ABPM
import { LogIn, PlugZap, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { Alert, Button, Card, PickerChoiceField, Segmented, Switch, TextField } from "@/modules/design_system";
import { useRoleLabels, useRoleSource } from "@/modules/users/roles";
import { api, ApiError, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";

interface Provider {
  enabled: boolean;
  kind: "ldap" | "oidc";
  domain: string;
  default_role: string;
  url: string;
  user_template: string;
  base_dn: string;
  issuer: string;
  client_id: string;
  ca_cert: string;
  has_client_secret: boolean;
}

/** Logowanie domenowe (LDAP / Active Directory albo OpenID Connect). Pola zapisują się po wyjściu z pola. */
export function DomainLoginCard({ authEnabled }: { authEnabled: boolean }) {
  const t = useT();
  const roleSource = useRoleSource("/role-options?assignable=domain");
  const roleLabel = useRoleLabels();
  const [provider, setProvider] = useState<Provider | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tested, setTested] = useState(false);
  const [testing, setTesting] = useState(false);
  // nowy klucz czyści pole sekretu po zapisie
  const [secretSaves, setSecretSaves] = useState(0);
  // rodzaj wybrany, ale jeszcze niezapisany: włączone logowanie przełączy się dopiero na komplet danych
  const [pending, setPending] = useState<Provider["kind"] | null>(null);

  useEffect(() => {
    api<Provider>("/auth/provider").then(setProvider, (e: unknown) => setError(humanMessage(e)));
  }, []);

  const save = async (body: Record<string, unknown>) => {
    setError(null);
    setTested(false);
    try {
      setProvider(await api<Provider>("/auth/provider", { method: "PUT", body }));
    } catch (e) {
      setError(humanMessage(e));
    }
  };

  const chooseKind = async (kind: Provider["kind"], confirmed = false) => {
    setError(null);
    setTested(false);
    if (kind === provider?.kind) {
      setPending(null);
      return;
    }
    try {
      setProvider(await api<Provider>("/auth/provider", { method: "PUT", body: { kind } }));
      setPending(null);
    } catch (e) {
      const incomplete = e instanceof ApiError && e.code === "identity.bad_provider";
      if (incomplete) setPending(kind);
      // przy samym wyborze braki są oczywiste (pola są puste), po „Przełącz” mówimy, czego brakuje
      if (!incomplete || confirmed) setError(humanMessage(e));
    }
  };

  const test = async () => {
    setError(null);
    setTested(false);
    setTesting(true);
    try {
      await api(`/auth/provider/test${pending ? `?kind=${pending}` : ""}`, { method: "POST" });
      setTested(true);
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setTesting(false);
    }
  };

  if (!provider) return error ? <Alert>{error}</Alert> : null;
  const shown = pending ?? provider.kind;
  const field = (key: "domain" | "url" | "user_template" | "base_dn" | "issuer" | "client_id", label: string, placeholder?: string) => (
    <TextField label={label} value={provider[key]} placeholder={placeholder} onCommit={(v) => void save({ [key]: v.trim() })} />
  );

  return (
    <Card title={t("sso.title")} icon={LogIn}>
      {!authEnabled && <p className="text-xs text-warning">{t("sso.auth_off")}</p>}
      <Switch label={t("sso.enabled")} checked={provider.enabled} onChange={(enabled) => void save({ enabled })} />
      {error && <Alert>{error}</Alert>}
      <Segmented<Provider["kind"]>
        label={t("sso.kind")}
        value={shown}
        onChange={(kind) => void chooseKind(kind)}
        options={(["ldap", "oidc"] as const).map((k) => ({ value: k, label: t(`sso.kind.${k}`) }))}
      />
      {pending && (
        <div className="space-y-2">
          <p role="status" className="text-xs text-warning">
            {t("sso.pending", { current: t(`sso.kind.${provider.kind}`) })}
          </p>
          <Button variant="primary" onClick={() => void chooseKind(pending, true)}>
            {t("sso.switch", { kind: t(`sso.kind.${pending}`) })}
          </Button>
        </div>
      )}
      {field("domain", t("sso.domain"), "firma.pl")}
      {shown === "ldap" ? (
        <>
          {field("url", t("sso.url"), "ldaps://dc1.firma.pl")}
          {field("user_template", t("sso.user_template"), "{login}@{domain}")}
          {field("base_dn", t("sso.base_dn"), t("sso.base_dn.auto"))}
        </>
      ) : (
        <>
          <p className="text-xs text-muted">{t("sso.oidc_hint")}</p>
          {field("issuer", t("sso.issuer"), "https://sso.firma.pl/realms/firma")}
          {field("client_id", t("sso.client_id"))}
          <TextField
            key={secretSaves}
            type="password"
            label={t("sso.client_secret")}
            value=""
            placeholder={provider.has_client_secret ? t("sso.client_secret.set") : undefined}
            onCommit={(v) => v && void save({ client_secret: v }).then(() => setSecretSaves((n) => n + 1))}
          />
          {provider.has_client_secret && (
            <Button onClick={() => void save({ client_secret: "" })}>
              <Trash2 size={14} aria-hidden />
              {t("sso.client_secret.clear")}
            </Button>
          )}
        </>
      )}
      <TextField rows={4} mono label={t("sso.ca_cert")} value={provider.ca_cert} onCommit={(v) => void save({ ca_cert: v.trim() })} />
      <div className="flex flex-col items-start gap-1">
        <span aria-hidden className="text-sm text-muted">
          {t("sso.default_role")}
        </span>
        <PickerChoiceField modalOnly labelHidden label={t("sso.default_role")} source={roleSource} value={provider.default_role} currentLabel={roleLabel(provider.default_role)} onChange={(r) => void save({ default_role: r })} />
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <Button onClick={() => void test()} busy={testing}>
          <PlugZap size={14} aria-hidden />
          {t("sso.test")}
        </Button>
        {tested && (
          <p role="status" className="text-sm text-success">
            {t("sso.tested")}
          </p>
        )}
      </div>
    </Card>
  );
}
