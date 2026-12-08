// SPDX-License-Identifier: LicenseRef-ABPM
import { KeyRound, Mail } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { Alert, Button, Card, InputField, LinkButton } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";

type Link = { state: "checking" } | { state: "valid"; login: string } | { state: "invalid"; message: string };

/**
 * Publiczna strona hasła. Z tokenem po `#` (link z e-maila) ustawia nowe hasło, bez niego pozwala poprosić o link.
 * Token od razu znika z paska adresu, żeby nie został w historii przeglądarki.
 */
export function SetPasswordPage() {
  const t = useT();
  const location = useLocation();
  const navigate = useNavigate();
  const [token] = useState(() => location.hash.slice(1));

  useEffect(() => {
    if (location.hash) navigate(location.pathname, { replace: true });
  }, [location, navigate]);

  return (
    <main className="grid min-h-screen place-items-center bg-bg p-4">
      <div className="w-full max-w-sm">
        <Card title={t(token ? "password.title" : "password.forgot_title")} icon={KeyRound}>
          {token ? <NewPassword token={token} /> : <RequestLink />}
          <LinkButton to="/" replace variant="ghost">
            {t("password.to_login")}
          </LinkButton>
        </Card>
      </div>
    </main>
  );
}

function NewPassword({ token }: { token: string }) {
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
      (e: unknown) => setLink({ state: "invalid", message: humanMessage(e) }),
    );
  }, [token]);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (password !== repeat) {
      setError(t("password.mismatch"));
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await api("/auth/password-link/use", { method: "POST", body: { token, new_password: password } });
      setDone(true);
    } catch (e) {
      setError(humanMessage(e));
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
        <RequestLink />
      </>
    );
  }
  return (
    <form onSubmit={(e) => void submit(e)} noValidate className="space-y-4">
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

function RequestLink() {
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
      await api("/auth/forgot", { method: "POST", body: { login: login.trim() } });
      setSent(true);
    } catch (e) {
      setError(humanMessage(e));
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
    <form onSubmit={(e) => void submit(e)} noValidate className="space-y-4">
      <InputField label={t("auth.username_or_email")} value={login} onChange={setLogin} autoComplete="username" required />
      {error && <Alert>{error}</Alert>}
      <Button type="submit" variant="primary" busy={busy} disabled={!login.trim()}>
        <Mail size={14} aria-hidden />
        {t("password.send")}
      </Button>
    </form>
  );
}
