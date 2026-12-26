// SPDX-License-Identifier: LicenseRef-ABPM
import { Mail, Send } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { Alert, Button, Card, InputField, Segmented, Switch, TextField } from "@/modules/design_system";
import { CredentialPicker } from "@/modules/services/CredentialPicker";
import type { Credential } from "@/modules/services/credentialKinds";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";

type Security = "starttls" | "ssl" | "none";

interface MailSettings {
  host: string;
  port: number;
  security: Security;
  username: string;
  from_address: string;
  from_name: string;
  app_url: string;
  ca_cert: string;
  agent_domains: string;
  /** poczekalnia wiadomości agentów w minutach, 0 = wyłączona */
  hold_minutes: number;
  self_reset: boolean;
  /** poświadczenie, którym skrzynka się loguje (bez sekretu) */
  credential: Pick<Credential, "id" | "name" | "kind"> | null;
  can_send: boolean;
  can_send_links: boolean;
}

/** Zwyczajowe porty: zmiana szyfrowania przestawia port, jeśli był domyślny dla poprzedniego. */
const PORTS: Record<Security, number> = { starttls: 587, ssl: 465, none: 25 };

/** Konto pocztowe, przez które XBPM wysyła wiadomości. Pola zapisują się po wyjściu z pola. */
export function MailCard() {
  const t = useT();
  const [mail, setMail] = useState<MailSettings | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [to, setTo] = useState("");
  const [sent, setSent] = useState(false);
  const [sending, setSending] = useState(false);

  useEffect(() => {
    api<MailSettings>("/auth/mail").then(setMail, (e: unknown) => setError(humanMessage(e)));
  }, []);

  const save = async (body: Record<string, unknown>) => {
    setError(null);
    setSent(false);
    try {
      setMail(await api<MailSettings>("/auth/mail", { method: "PUT", body }));
    } catch (e) {
      setError(humanMessage(e));
    }
  };

  const test = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    setSent(false);
    setSending(true);
    try {
      await api("/auth/mail/test", { method: "POST", body: { to: to.trim() } });
      setSent(true);
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setSending(false);
    }
  };

  if (!mail) return error ? <Alert>{error}</Alert> : null;
  const field = (key: "host" | "username" | "from_address" | "from_name" | "app_url" | "agent_domains", label: string, placeholder?: string) => (
    <TextField label={label} value={mail[key]} placeholder={placeholder} onCommit={(v) => void save({ [key]: v.trim() })} />
  );
  const security = (next: Security) => void save({ security: next, ...(mail.port === PORTS[mail.security] ? { port: PORTS[next] } : {}) });

  return (
    <>
      {error && <Alert>{error}</Alert>}
      <Card title={t("mail.server")} icon={Mail} info={t("mail.server.hint")} collapseKey="mail-server">
        {field("host", t("mail.host"), "smtp.firma.pl")}
        <div className="flex flex-col items-start gap-1">
          <span aria-hidden className="text-sm text-muted">
            {t("mail.security")}
          </span>
          <Segmented<Security> label={t("mail.security")} value={mail.security} onChange={security} options={(["starttls", "ssl", "none"] as const).map((s) => ({ value: s, label: t(`mail.security.${s}`) }))} />
        </div>
        <TextField type="number" label={t("mail.port")} value={String(mail.port)} onCommit={(v) => void save({ port: Number.parseInt(v, 10) })} />
        <CredentialPicker label={t("mail.credential")} value={mail.credential?.id ?? null} creds={mail.credential ? [mail.credential as Credential] : []} onChange={(id) => void save({ credential_id: id ?? "" })} />
        {mail.credential && mail.credential.kind !== "basic" && field("username", t("mail.username"), mail.from_address)}
        {field("from_address", t("mail.from_address"), "xbpm@firma.pl")}
        {field("from_name", t("mail.from_name"), "XBPM")}
        <TextField rows={3} mono label={t("mail.ca_cert")} value={mail.ca_cert} onCommit={(v) => void save({ ca_cert: v.trim() })} />
        <form onSubmit={(e) => void test(e)} noValidate className="flex flex-wrap items-end gap-3">
          <InputField label={t("mail.test_to")} value={to} onChange={setTo} className="min-w-0 flex-1" />
          <Button type="submit" busy={sending} disabled={!mail.can_send || !to.trim()}>
            <Send size={14} aria-hidden />
            {t("mail.test")}
          </Button>
        </form>
        {sent && (
          <p role="status" className="text-sm text-success">
            {t("mail.tested")}
          </p>
        )}
      </Card>
      <Card title={t("mail.agents")} info={t("mail.agents.hint")} collapseKey="mail-agents">
        {field("agent_domains", t("mail.agent_domains"), mail.from_address.split("@")[1] || "firma.pl")}
        <TextField type="number" label={t("effects.hold.mail")} value={mail.hold_minutes ? String(mail.hold_minutes) : ""} placeholder={t("effects.hold.off")} onCommit={(v) => void save({ hold_minutes: Number.parseInt(v, 10) || 0 })} />
      </Card>
      <Card title={t("mail.links")} collapseKey="mail-links">
        {field("app_url", t("mail.app_url"), window.location.origin)}
        {!mail.can_send_links && <p className="text-xs text-warning">{t("mail.links.missing")}</p>}
        <Switch label={t("mail.self_reset")} checked={mail.self_reset} onChange={(self_reset) => void save({ self_reset })} />
      </Card>
    </>
  );
}
