// SPDX-License-Identifier: LicenseRef-ABPM
import { ArrowLeft, ArrowRight, Loader2 } from "lucide-react";
import { useEffect, useId, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { Alert, Button, InputField } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import { useCurrentUser } from "./CurrentUser";
import { LocaleSwitcher } from "./LocaleSwitcher";
import { LogoMark } from "./Logo";
import { OceanBackdrop } from "./OceanBackdrop";

/** Jedna strona logowania: przeszklona karta nad morzem. Z `domain` hasło idzie do dostawcy tożsamości. */
function LoginScene({ domain, expired, canReset }: { domain?: string; expired: boolean; canReset?: boolean }) {
  const t = useT();
  const titleId = useId();
  const { login } = useCurrentUser();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [oops, setOops] = useState(0);

  useEffect(() => {
    if (!oops) return;
    const id = window.setTimeout(() => setOops(0), 600);
    return () => window.clearTimeout(id);
  }, [oops]);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (busy) return;
    if (!username.trim() || !password) {
      setError(t("auth.fill_both"));
      setOops(Date.now());
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await login(username.trim(), password, !!domain);
    } catch (err) {
      setError(humanMessage(err));
      setOops(Date.now());
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="relative grid min-h-screen place-items-center p-4">
      <form
        onSubmit={submit}
        noValidate
        aria-labelledby={titleId}
        className={cn("login-card login-rise pointer-events-auto relative w-full max-w-sm space-y-4 rounded-2xl p-6", oops && "login-shake")}
      >
        <div className="flex items-center gap-3">
          <LogoMark size={34} />
          <h1 id={titleId} className="text-lg font-semibold tracking-wide text-text">
            {domain ? t("auth.domain_title", { domain }) : t("app.name")}
          </h1>
        </div>
        <InputField label={t(domain ? "auth.username" : "auth.username_or_email")} value={username} onChange={setUsername} autoComplete="username" required />
        <InputField label={t("auth.password")} value={password} onChange={setPassword} type="password" autoComplete="current-password" required />
        {canReset && (
          <p className="-mt-2 text-right">
            <Link to="/public/password" className="text-xs text-muted underline hover:text-text">
              {t("auth.forgot")}
            </Link>
          </p>
        )}
        {expired && <Alert>{t("auth.session_expired")}</Alert>}
        {error && <Alert>{error}</Alert>}
        <Button type="submit" variant="primary" busy={busy} className="w-full py-2.5 text-base">
          {busy && <Loader2 size={18} className="animate-spin" aria-hidden />}
          {t("auth.login")}
        </Button>
      </form>
    </div>
  );
}

const PAGE_COOKIE = "abpm_login_page";
/** Czas przejazdu między stronami, taki sam jak w `.login-slider` (index.css). */
const SLIDE_MS = 1400;

/** Ostatnio wybrana strona logowania, pamiętana w ciasteczku przez rok. */
function readPage(): "local" | "domain" {
  return document.cookie.split("; ").includes(`${PAGE_COOKIE}=domain`) ? "domain" : "local";
}

function savePage(page: "local" | "domain") {
  // przy zablokowanych ciasteczkach zapis jest pomijany i wybór działa do przeładowania
  document.cookie = `${PAGE_COOKIE}=${page}; path=/; max-age=${60 * 60 * 24 * 365}; SameSite=Lax`;
}

/** Ekran logowania. Gdy administrator włączył logowanie domenowe, cały widok przewija się na drugą stronę. */
export function LoginPage() {
  const t = useT();
  const { expired } = useCurrentUser();
  // undefined: jeszcze nie wiadomo, czy jest logowanie domenowe
  const [domain, setDomain] = useState<string | null | undefined>(undefined);
  const [page, setPage] = useState(readPage);
  const [canReset, setCanReset] = useState(false);
  // W trakcie przejazdu animacje kart stoją, inaczej przejazd się tnie (morze płynie dalej).
  const [sliding, setSliding] = useState(false);

  useEffect(() => {
    if (!sliding) return;
    const id = window.setTimeout(() => setSliding(false), SLIDE_MS);
    return () => window.clearTimeout(id);
  }, [sliding, page]);

  useEffect(() => {
    api<{ domain?: string; password_reset?: boolean }>("/auth/status").then(
      (r) => {
        setDomain(r.domain ?? null);
        setCanReset(!!r.password_reset);
      },
      () => setDomain(null),
    );
  }, []);

  const onDomain = !!domain && page === "domain";
  const go = (next: "local" | "domain") => {
    setPage(next);
    savePage(next);
    setSliding(true);
  };

  // Zapamiętana strona domenowa: czekamy na odpowiedź i pokazujemy ją od razu, bez przejazdu ze strony lokalnej.
  if (domain === undefined && page === "domain") return <main aria-busy className="login-water login-domain min-h-screen" />;

  return (
    <main className={cn("relative min-h-screen overflow-hidden", sliding && "login-sliding")}>
      <LocaleSwitcher />
      {/* Jedno morze dla obu stron: przy przejściu na stronę domeny dzień płynnie przechodzi w zmierzch. */}
      <OceanBackdrop dusk={onDomain} />
      <div className={cn("login-slider pointer-events-none flex min-h-screen", onDomain && "login-slider-domain")}>
        <div className="login-slide w-full shrink-0" data-active={!onDomain || undefined} data-testid="login-local">
          <LoginScene expired={expired && !onDomain} canReset={canReset} />
        </div>
        {domain && (
          <div className="login-slide w-full shrink-0" data-active={onDomain || undefined} data-testid="login-domain">
            <LoginScene domain={domain} expired={expired && onDomain} />
          </div>
        )}
      </div>
      {domain && (
        <button type="button" onClick={() => go(onDomain ? "local" : "domain")} className={cn("login-switch absolute top-1/2 z-30 flex -translate-y-1/2 items-center gap-2", onDomain ? "left-0 rounded-r-full" : "right-0 rounded-l-full")}>
          {onDomain && <ArrowLeft size={18} aria-hidden />}
          <span className="max-sm:sr-only">{t(onDomain ? "auth.to_local" : "auth.to_domain")}</span>
          {!onDomain && <ArrowRight size={18} aria-hidden />}
        </button>
      )}
    </main>
  );
}
