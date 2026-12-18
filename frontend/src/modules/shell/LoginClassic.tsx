// SPDX-License-Identifier: LicenseRef-ABPM
import { useId, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { Alert, Button, InputField, Segmented } from "@/modules/design_system";
import { humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { useCurrentUser } from "./CurrentUser";
import { LocaleSwitcher } from "./LocaleSwitcher";
import { LogoMark } from "./Logo";

/**
 * Klasyczny ekran logowania w stylu strony portalu: neutralne tło, jedna karta z logo, granatowy przycisk.
 * Konto domenowe to przełącznik nad polami (jedna karta, bez przewijania stron).
 */
export function ClassicLogin({ domain, canReset }: { domain: string | null; canReset: boolean }) {
  const t = useT();
  const titleId = useId();
  const { login, expired } = useCurrentUser();
  const [mode, setMode] = useState<"local" | "domain">("local");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const onDomain = !!domain && mode === "domain";

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (busy) return;
    if (!username.trim() || !password) {
      setError(t("auth.fill_both"));
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await login(username.trim(), password, onDomain);
    } catch (err) {
      setError(humanMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="relative grid min-h-screen place-items-center bg-bg p-4" data-testid="login-classic">
      <LocaleSwitcher />
      <form onSubmit={submit} noValidate aria-labelledby={titleId} className="w-full max-w-sm space-y-5 rounded-2xl border border-border bg-surface p-8 shadow-xl">
        <div className="flex items-center gap-3">
          <LogoMark size={40} />
          <h1 id={titleId} className="flex flex-col leading-tight">
            <strong className="text-lg tracking-widest text-text">{t("app.name")}</strong>
            <small className="text-xs text-muted">{onDomain ? t("auth.domain_title", { domain: domain ?? "" }) : t("auth.classic.by")}</small>
          </h1>
        </div>
        {domain && (
          <Segmented<"local" | "domain">
            label={t("auth.classic.account")}
            value={mode}
            onChange={(next) => {
              setMode(next);
              setError(null);
            }}
            options={[
              { value: "local", label: t("auth.to_local") },
              { value: "domain", label: t("auth.to_domain") },
            ]}
          />
        )}
        <div className="space-y-3">
          <InputField label={t(onDomain ? "auth.username" : "auth.username_or_email")} value={username} onChange={setUsername} autoComplete="username" required />
          <InputField label={t("auth.password")} value={password} onChange={setPassword} type="password" autoComplete="current-password" required />
        </div>
        {canReset && !onDomain && (
          <p className="text-right text-sm">
            <Link to="/public/password" className="text-accent underline">
              {t("auth.forgot")}
            </Link>
          </p>
        )}
        {((expired && !onDomain) || error) && (
          <div className="space-y-2">
            {expired && !onDomain && <Alert>{t("auth.session_expired")}</Alert>}
            {error && <Alert>{error}</Alert>}
          </div>
        )}
        <Button type="submit" variant="primary" busy={busy} className="w-full py-2">
          {t("auth.login")}
        </Button>
      </form>
    </main>
  );
}
