// SPDX-License-Identifier: LicenseRef-ABPM
import { ArrowRight, Eye, EyeOff, Info, Loader2, Lock, User, type LucideIcon } from "lucide-react";
import { useId, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { Alert, Segmented } from "@/modules/design_system";
import { humanMessage } from "@/shared/api";
import { DroneBattle } from "@/shared/drones";
import { useT } from "@/shared/i18n";
import { NeuralOctopus } from "@/shared/NeuralOctopus";
import { useCurrentUser } from "./CurrentUser";
import { LocaleSwitcher } from "./LocaleSwitcher";
import { LogoMark } from "./Logo";
import { isCritterLook, useLogo, useLook, usePhoto } from "@/shared/look";
import { PhotoBackdrop } from "@/shared/photo";
import { CRITTERS } from "@/shared/worlds";
import { LoginOctopus, type OctoMood } from "./LoginOctopus";


/** Pole z ikoną i pływającą etykietą; hasło ma przycisk pokazania znaków. */
function Field({ label, icon: Icon, value, onChange, type = "text", autoComplete }: { label: string; icon: LucideIcon; value: string; onChange: (v: string) => void; type?: "text" | "password"; autoComplete: string }) {
  const t = useT();
  const id = useId();
  const [shown, setShown] = useState(false);
  return (
    <div className="lc-field">
      <input id={id} value={value} onChange={(e) => onChange(e.target.value)} type={type === "password" && shown ? "text" : type} autoComplete={autoComplete} placeholder=" " required />
      <label htmlFor={id}>{label}</label>
      <Icon size={18} aria-hidden className="lc-icon" />
      {type === "password" && (
        <button type="button" onClick={() => setShown((v) => !v)} aria-label={t("auth.classic.show")} aria-pressed={shown} className="absolute right-3 top-1/2 -translate-y-1/2 rounded-md p-1 text-muted hover:text-text">
          {shown ? <EyeOff size={18} aria-hidden /> : <Eye size={18} aria-hidden />}
        </button>
      )}
    </div>
  );
}

/** Lewy panel: płynące kolory, neuronowa ośmiornica z biegnącymi impulsami (styl `drones`: obrona powietrzna) i jedno hasło. */
function Hero() {
  const t = useT();
  const company = useLogo();
  const look = useLook();
  const drones = look === "drones";
  const photo = usePhoto();
  const critters = photo || isCritterLook(look);
  const Scene = isCritterLook(look) ? CRITTERS[look].Scene : null;
  // pole dronów i tła części stylów są zawsze ciemne, więc napisy na nich są jasne także w jasnym motywie
  const night = isCritterLook(look) && !!CRITTERS[look].night;
  const day = isCritterLook(look) && !!CRITTERS[look].day;
  const ink = photo || night ? "text-white [text-shadow:0_2px_12px_rgb(0_0_0/0.85)]" : day ? "text-slate-900 [text-shadow:0_1px_10px_rgb(255_255_255/0.9)]" : drones ? "text-slate-100" : "text-text";
  return (
    <section className="lc-hero relative hidden flex-1 overflow-hidden lg:block">
      {photo ? (
        <>
          <PhotoBackdrop className="absolute inset-0" />
          {/* zdjęcia dzienne bywają jasne: przyciemnienie pod hasłem */}
          <span aria-hidden className="absolute inset-x-0 top-0 h-2/3 bg-gradient-to-b from-black/60 to-transparent" />
        </>
      ) : Scene ? (
        <Scene className="!absolute inset-0" />
      ) : drones ? (
        <DroneBattle town className="absolute inset-0" />
      ) : (
        <>
          <span aria-hidden className="lc-blob -left-24 -top-24 h-96 w-96 bg-accent" />
          <span aria-hidden className="lc-blob -bottom-32 right-0 h-[28rem] w-[28rem] bg-accent" style={{ animationDelay: "-6s", opacity: 0.3 }} />
          <NeuralOctopus className="absolute inset-0 h-full w-full" />
        </>
      )}
      <div aria-hidden className={`absolute left-12 top-10 flex items-center gap-3 ${ink}`}>
        <LogoMark size={36} />
        {!company && <span className="text-lg font-semibold tracking-widest">{t("app.name")}</span>}
      </div>
      <p className={`lc-rise absolute inset-x-12 text-5xl font-bold leading-[1.1] tracking-tight ${critters ? "top-28" : "bottom-14"} ${ink}`}>
        {t("auth.classic.tagline.work")}
        <br />
        <span className={photo || night ? "text-amber-300" : day ? "text-orange-800" : drones ? "text-teal-300" : "text-accent"}>{t("auth.classic.tagline.decide")}</span>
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
  const look = useLook();
  const critters = usePhoto() || isCritterLook(look);
  // postać stylu nad formularzem: patrzy w pole loginu, przy haśle zasłania oczy
  const [focus, setFocus] = useState<"user" | "pass" | null>(null);
  const mood: OctoMood = busy ? "happy" : error ? "oops" : focus === "pass" ? "shy" : focus === "user" ? "look-down" : "idle";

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
      <div className="relative grid w-full place-items-center overflow-hidden p-4 lg:w-[34rem] lg:shrink-0 lg:p-10">
        <span aria-hidden className="lc-blob -right-32 top-10 h-72 w-72 bg-accent" style={{ opacity: 0.18 }} />
        <form
          onSubmit={submit}
          onFocus={(e) => {
            const el = e.target as EventTarget;
            setFocus(el instanceof HTMLInputElement ? (el.autocomplete === "current-password" ? "pass" : "user") : null);
          }}
          onBlur={() => setFocus(null)}
          noValidate aria-labelledby={titleId} className="lc-rise relative w-full max-w-sm">
          <span aria-hidden className="lc-glow" />
          <div className="lc-card space-y-5 p-8">
          <div className="flex flex-col items-center gap-3">
            {critters ? <LoginOctopus mood={mood} hue={205} className="h-32 w-32" /> : <LogoMark size={56} className="drop-shadow-lg" />}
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
            <Field label={t(onDomain ? "auth.username" : "auth.username_or_email")} icon={User} value={username} onChange={setUsername} autoComplete="username" />
            <Field label={t("auth.password")} icon={Lock} value={password} onChange={setPassword} type="password" autoComplete="current-password" />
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
          <button type="submit" disabled={busy} aria-busy={busy || undefined} className="lc-go flex h-12 w-full items-center justify-center gap-2 rounded-xl text-base font-semibold disabled:opacity-70">
            {t("auth.login")}
            {busy ? <Loader2 size={18} className="animate-spin" aria-hidden /> : <ArrowRight size={18} aria-hidden className="lc-arrow" />}
          </button>
          </div>
        </form>
      </div>
    </main>
  );
}
