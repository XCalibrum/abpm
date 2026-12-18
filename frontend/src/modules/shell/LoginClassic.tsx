// SPDX-License-Identifier: LicenseRef-ABPM
import { Info } from "lucide-react";
import { useId, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { Alert, Button, InputField, Segmented } from "@/modules/design_system";
import { humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { useCurrentUser } from "./CurrentUser";
import { LocaleSwitcher } from "./LocaleSwitcher";
import { LogoMark } from "./Logo";
import { NeuralOctopus } from "./NeuralOctopus";

/** Lewy panel: płynące kolory, neuronowa ośmiornica z biegnącymi impulsami i jedno hasło. */
function Hero() {
  const t = useT();
  return (
    <section className="lc-hero relative hidden flex-1 overflow-hidden lg:block">
      <span aria-hidden className="lc-blob -left-24 -top-24 h-96 w-96 bg-accent" />
      <span aria-hidden className="lc-blob -bottom-32 right-0 h-[28rem] w-[28rem] bg-accent" style={{ animationDelay: "-6s", opacity: 0.3 }} />
      <NeuralOctopus className="absolute inset-0 h-full w-full" />
      <div aria-hidden className="absolute left-12 top-10 flex items-center gap-3 text-text">
        <LogoMark size={36} />
        <span className="text-lg font-semibold tracking-widest">{t("app.name")}</span>
      </div>
      <p className="lc-rise absolute inset-x-12 bottom-14 text-5xl font-bold leading-[1.1] tracking-tight text-text">
        {t("auth.classic.tagline.work")}
        <br />
        <span className="text-accent">{t("auth.classic.tagline.decide")}</span>
      </p>
    </section>
  );
}

/**
 * Klasyczny ekran logowania: po lewej żywy schemat procesu, po prawej karta z formularzem
 * (na wąskich ekranach sama karta). Konto domenowe to przełącznik nad polami.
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
  const [help, setHelp] = useState(false);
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
    <main className="relative flex min-h-screen bg-bg" data-testid="login-classic">
      <LocaleSwitcher />
      <Hero />
      <div className="grid w-full place-items-center p-4 lg:w-[34rem] lg:shrink-0 lg:p-10">
        <form onSubmit={submit} noValidate aria-labelledby={titleId} className="lc-rise w-full max-w-sm space-y-5">
          <div className="flex items-center gap-3 lg:hidden">
            <LogoMark size={40} />
          </div>
          <h1 id={titleId} className="sr-only">
            {domain && onDomain ? t("auth.domain_title", { domain }) : t("app.name")}
          </h1>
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
          {!onDomain && (
            <div className="text-right text-sm">
              {canReset ? (
                <Link to="/public/password" className="text-accent underline">
                  {t("auth.forgot")}
                </Link>
              ) : (
                <button type="button" onClick={() => setHelp((v) => !v)} aria-expanded={help} className="text-accent underline">
                  {t("auth.forgot")}
                </button>
              )}
            </div>
          )}
          {help && !canReset && (
            <p role="note" className="flex items-start gap-2 rounded-lg border border-border bg-raised px-3 py-2 text-sm text-muted">
              <Info size={16} className="mt-0.5 shrink-0" aria-hidden />
              {t("auth.classic.forgot_help")}
            </p>
          )}
          {((expired && !onDomain) || error) && (
            <div className="space-y-2">
              {expired && !onDomain && <Alert>{t("auth.session_expired")}</Alert>}
              {error && <Alert>{error}</Alert>}
            </div>
          )}
          <Button type="submit" variant="primary" busy={busy} className="w-full py-2.5 text-base">
            {t("auth.login")}
          </Button>
        </form>
      </div>
    </main>
  );
}
