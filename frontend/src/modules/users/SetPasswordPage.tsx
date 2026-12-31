// SPDX-License-Identifier: LicenseRef-ABPM
import { ArrowLeft, KeyRound, Mail } from "lucide-react";
import { useCallback, useEffect, useState, type FocusEvent, type FormEvent } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { Alert, Button, Card, InputField, LinkButton } from "@/modules/design_system";
import { LoginOctopus, type OctoMood, StyledBackdrop } from "@/modules/shell";
import { api, humanMessage } from "@/shared/api";
import { getLocale, useT } from "@/shared/i18n";
import { isCritterLook, useLook } from "@/shared/look";

type Link = { state: "checking" } | { state: "valid"; login: string } | { state: "invalid"; message: string };

/** Reakcje ośmiornicy, takie same jak na logowaniu: fokus na polu hasła, na innym polu, utrata fokusu i błąd. */
type MoodEvent = "pass" | "field" | "blur" | "oops";

/** Fokus na polu hasła wstydzi ośmiornicę, na innym polu patrzy w dół (jak na logowaniu). */
const onFieldFocus = (onEvent: (event: MoodEvent) => void) => (e: FocusEvent) => {
  const el = e.target as EventTarget;
  onEvent(el instanceof HTMLInputElement && el.type === "password" ? "pass" : "field");
};

/**
 * Publiczna strona hasła. Wyglądem jak ekran logowania w wybranym stylu. W morskim to samo morze (tylko bez statków),
 * poświata i ośmiornica siedząca na krawędzi karty, która reaguje na fokus i błędy. Z tokenem po `#`
 * (link z e-maila) ustawia nowe hasło, bez niego pozwala poprosić o link. Token od razu znika z paska
 * adresu, żeby nie został w historii przeglądarki.
 */
export function SetPasswordPage() {
  const t = useT();
  const look = useLook();
  const sea = look === "sea";
  const location = useLocation();
  const navigate = useNavigate();
  const [token] = useState(() => location.hash.slice(1));
  const [focus, setFocus] = useState<"pass" | "field" | null>(null);
  const [oops, setOops] = useState(0);

  useEffect(() => {
    if (location.hash) navigate(location.pathname, { replace: true });
  }, [location, navigate]);

  // Jak na logowaniu: kręcenie głową po błędzie chwilowe.
  useEffect(() => {
    if (!oops) return;
    const id = window.setTimeout(() => setOops(0), 900);
    return () => window.clearTimeout(id);
  }, [oops]);

  const onEvent = useCallback((event: MoodEvent) => {
    if (event === "oops") setOops(Date.now());
    else if (event === "blur") setFocus(null);
    else setFocus(event);
  }, []);

  const mood: OctoMood = oops ? "oops" : focus === "pass" ? "shy" : focus === "field" ? "look-down" : "idle";

  return (
    <main className="relative grid min-h-screen place-items-center overflow-hidden bg-bg p-4">
      {/* Tło jak na logowaniu, w morzu bez statków na horyzoncie: ta strona nie ma tonących statków. */}
      <StyledBackdrop error={!!oops} />
      {sea && <div aria-hidden className="login-halo pointer-events-none absolute left-1/2 top-1/2 h-[34rem] w-[34rem] -translate-x-1/2 -translate-y-1/2 rounded-full" />}
      <div className="login-rise relative z-10 w-full max-w-sm">
        {/* Ośmiornica siedzi na górnej krawędzi karty, jak na logowaniu trzyma krawędź karty. */}
        {isCritterLook(look) && <LoginOctopus mood={mood} hue={205} className="absolute left-1/2 top-0 h-28 w-28 -translate-x-1/2 -translate-y-full" />}
        {sea && <LoginOctopus mood={mood} className="absolute left-0 top-0 w-48 -translate-y-full" />}
        <Card title={t(token ? "password.title" : "password.forgot_title")} icon={KeyRound} className={sea ? "login-paper text-text shadow-[0_6px_16px_rgb(0_0_0/0.25)]" : "lc-card shadow-lg"}>
          {token ? <NewPassword token={token} onEvent={onEvent} /> : <RequestLink onEvent={onEvent} />}
          <LinkButton to="/" replace variant="secondary" className="w-full justify-center">
            <ArrowLeft size={14} aria-hidden />
            {t("password.to_login")}
          </LinkButton>
        </Card>
      </div>
    </main>
  );
}

function NewPassword({ token, onEvent }: { token: string; onEvent: (event: MoodEvent) => void }) {
  const t = useT();
  const [link, setLink] = useState<Link>({ state: "checking" });
  const [password, setPassword] = useState("");
  const [repeat, setRepeat] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);

  useEffect(() => {
    api<{ login: string }>("/auth/password-link/check", { method: "POST", body: { token } }).then(
      (r) => setLink({ state: "valid", login: r.login }),
      (e: unknown) => {
        setLink({ state: "invalid", message: humanMessage(e) });
        onEvent("oops");
      },
    );
  }, [token, onEvent]);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (password !== repeat) {
      setError(t("password.mismatch"));
      onEvent("oops");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await api("/auth/password-link/use", { method: "POST", body: { token, new_password: password } });
      setDone(true);
    } catch (e) {
      setError(humanMessage(e));
      onEvent("oops");
    } finally {
      setBusy(false);
    }
  };

  if (done) {
    return (
      <p role="status" className="text-sm text-success">
        {t("password.done")}
      </p>
    );
  }
  if (link.state === "checking") return null;
  if (link.state === "invalid") {
    return (
      <>
        <Alert>{link.message}</Alert>
        <RequestLink onEvent={onEvent} />
      </>
    );
  }
  return (
    <form onSubmit={(e) => void submit(e)} onFocus={onFieldFocus(onEvent)} onBlur={() => onEvent("blur")} noValidate className="space-y-4">
      <p className="break-words text-sm">{t("password.account", { login: link.login })}</p>
      {/* menedżer haseł zapisze nowe hasło pod właściwym loginem */}
      <input type="text" name="username" autoComplete="username" value={link.login} readOnly hidden />
      <InputField label={t("user.new_password")} value={password} onChange={setPassword} type="password" autoComplete="new-password" required />
      <InputField label={t("password.repeat")} value={repeat} onChange={setRepeat} type="password" autoComplete="new-password" required />
      <p className="text-xs text-muted">{t("password.rules")}</p>
      {error && <Alert>{error}</Alert>}
      <Button type="submit" variant="primary" busy={busy} disabled={!password || !repeat}>
        {t("password.save")}
      </Button>
    </form>
  );
}

function RequestLink({ onEvent }: { onEvent: (event: MoodEvent) => void }) {
  const t = useT();
  const [available, setAvailable] = useState<boolean | null>(null);
  const [login, setLogin] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);

  useEffect(() => {
    api<{ password_reset?: boolean }>("/auth/status").then(
      (r) => setAvailable(!!r.password_reset),
      () => setAvailable(false),
    );
  }, []);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api("/auth/forgot", { method: "POST", body: { login: login.trim(), locale: getLocale() } });
      setSent(true);
    } catch (e) {
      setError(humanMessage(e));
      onEvent("oops");
    } finally {
      setBusy(false);
    }
  };

  if (available === null) return null;
  if (!available) return <p className="text-sm text-muted">{t("password.ask_admin")}</p>;
  if (sent) {
    return (
      <p role="status" className="text-sm">
        {t("password.sent")}
      </p>
    );
  }
  return (
    <form onSubmit={(e) => void submit(e)} onFocus={onFieldFocus(onEvent)} onBlur={() => onEvent("blur")} noValidate className="space-y-4">
      <InputField label={t("auth.username_or_email")} value={login} onChange={setLogin} autoComplete="username" required />
      {error && <Alert>{error}</Alert>}
      <Button type="submit" variant="primary" busy={busy} disabled={!login.trim()}>
        <Mail size={14} aria-hidden />
        {t("password.send")}
      </Button>
    </form>
  );
}
