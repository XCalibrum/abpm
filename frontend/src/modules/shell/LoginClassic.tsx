// SPDX-License-Identifier: LicenseRef-ABPM
import { Bot, GitBranch, Info, Mail, ShieldCheck, UserCheck, Workflow, type LucideIcon } from "lucide-react";
import { useId, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { Alert, Button, InputField, Segmented } from "@/modules/design_system";
import { humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { useCurrentUser } from "./CurrentUser";
import { LocaleSwitcher } from "./LocaleSwitcher";
import { LogoMark } from "./Logo";

/** Bloczek schematu: ikona w kolorze rodzaju kroku na kafelku z delikatnym unoszeniem się. */
function Node({ icon: Icon, label, x, y, tone, delay }: { icon: LucideIcon; label: string; x: string; y: string; tone: string; delay: string }) {
  return (
    <div className="lc-node absolute flex items-center gap-2 rounded-xl border border-border bg-surface/90 px-3 py-2 shadow-lg backdrop-blur" style={{ left: x, top: y, animationDelay: delay }}>
      <span className="grid h-8 w-8 place-items-center rounded-lg" style={{ background: `rgb(var(${tone}) / 0.16)`, color: `rgb(var(${tone}))` }}>
        <Icon size={18} aria-hidden />
      </span>
      <span className="text-sm font-medium text-text">{label}</span>
    </div>
  );
}

/** Lewy panel: płynące kolory, schemat procesu z impulsem biegnącym po połączeniach i hasło produktu. */
function Hero() {
  const t = useT();
  return (
    <section aria-hidden className="lc-hero relative hidden flex-1 overflow-hidden lg:block">
      <span className="lc-blob -left-24 -top-24 h-96 w-96 bg-accent" />
      <span className="lc-blob -bottom-32 right-0 h-[28rem] w-[28rem] bg-accent" style={{ animationDelay: "-6s", opacity: 0.3 }} />
      <div className="absolute left-12 top-10 flex items-center gap-3 text-text">
        <LogoMark size={36} />
        <span className="text-lg font-semibold tracking-widest">{t("app.name")}</span>
      </div>
      <div className="absolute inset-x-12 top-[22%] h-[34%] max-w-xl">
        <svg viewBox="0 0 520 240" className="absolute inset-0 h-full w-full overflow-visible" fill="none">
          <g strokeWidth={2} strokeLinecap="round" style={{ stroke: "rgb(var(--accent) / 0.7)" }}>
            <path className="lc-flow" d="M 110 40 C 190 40, 170 120, 260 120" />
            <path className="lc-flow" d="M 110 200 C 190 200, 170 120, 260 120" />
            <path className="lc-flow" d="M 330 120 C 390 120, 380 40, 440 40" />
            <path className="lc-flow" d="M 330 120 C 390 120, 380 200, 440 200" />
          </g>
          <circle r={5} style={{ fill: "rgb(var(--accent))" }}>
            <animateMotion dur="3.2s" repeatCount="indefinite" path="M 110 40 C 190 40, 170 120, 260 120 L 330 120 C 390 120, 380 200, 440 200" />
          </circle>
          <circle r={4} style={{ fill: "rgb(var(--accent) / 0.7)" }}>
            <animateMotion dur="3.2s" begin="-1.6s" repeatCount="indefinite" path="M 110 200 C 190 200, 170 120, 260 120 L 330 120 C 390 120, 380 40, 440 40" />
          </circle>
        </svg>
        <Node icon={Mail} label={t("auth.classic.node.start")} x="0%" y="2%" tone="--accent" delay="0s" />
        <Node icon={Bot} label={t("auth.classic.node.agent")} x="0%" y="76%" tone="--accent" delay="-2s" />
        <Node icon={GitBranch} label={t("auth.classic.node.decision")} x="44%" y="38%" tone="--accent" delay="-1s" />
        <Node icon={UserCheck} label={t("auth.classic.node.human")} x="76%" y="2%" tone="--accent" delay="-3s" />
        <Node icon={Workflow} label={t("auth.classic.node.process")} x="76%" y="76%" tone="--accent" delay="-4s" />
      </div>
      <div className="absolute inset-x-12 bottom-14 max-w-xl space-y-3">
        <p className="text-3xl font-semibold leading-tight text-text">{t("auth.classic.tagline")}</p>
        <p className="flex items-center gap-2 text-sm text-muted">
          <ShieldCheck size={16} aria-hidden />
          {t("auth.classic.trust")}
        </p>
      </div>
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
          <h1 id={titleId} className="space-y-1">
            <span className="block text-3xl font-semibold tracking-tight text-text">{t("auth.classic.welcome")}</span>
            <span className="block text-sm font-normal text-muted">{onDomain ? t("auth.domain_title", { domain: domain ?? "" }) : t("auth.classic.sub")}</span>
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
