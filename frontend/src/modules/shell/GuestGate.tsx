// SPDX-License-Identifier: LicenseRef-ABPM
import { useState, type FormEvent } from "react";
import { Alert, Button, InputField } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useLocale, useT } from "@/shared/i18n";

/** Sesja gościa tylko w tej karcie przeglądarki (ciasteczko odpada: most je usuwa, a ramka blokuje). */
const key = (token: string) => `xbpm.guest.${token}`;
export const guestSession = (token: string) => sessionStorage.getItem(key(token)) ?? "";
export const forgetGuest = (token: string) => sessionStorage.removeItem(key(token));
export const guestHeaders = (token: string): Record<string, string> => {
  const session = guestSession(token);
  return session ? { "X-XBPM-Guest": session } : {};
};

/** Adres i kod z linku w wiadomości (po `#`, więc nie trafiają do logów). Linkiem tylko wypełniamy pola. */
function fromLink(): { email: string; code: string } {
  const found = new URLSearchParams(window.location.hash.slice(1));
  return { email: found.get("e") ?? "", code: found.get("k") ?? "" };
}

/** Mały ekran przed formularzem albo stroną: e-mail i kod jednorazowy. */
export function GuestGate({ base, token, canSend, onLogin }: { /** publiczne API elementu, np. `/public-forms/<token>` */ base: string; /** klucz sesji w tej karcie */ token: string; canSend: boolean; onLogin: () => void }) {
  const t = useT();
  const locale = useLocale();
  const [link] = useState(fromLink);
  const [email, setEmail] = useState(link.email);
  const [code, setCode] = useState(link.code);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState(false);

  const login = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const found = await api<{ token: string }>(`${base}/guest/login`, { method: "POST", body: { email, code } });
      sessionStorage.setItem(key(token), found.token);
      // kod działa raz, więc nie zostaje w adresie
      if (window.location.hash) window.history.replaceState(window.history.state, "", window.location.pathname + window.location.search);
      onLogin();
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };
  const send = async () => {
    setError(null);
    setSent(false);
    if (!email.trim()) {
      setError(t("pubform.guest.email_first"));
      return;
    }
    try {
      await api(`${base}/guest/code`, { method: "POST", body: { email } });
      setSent(true);
    } catch (e) {
      setError(humanMessage(e));
    }
  };

  return (
    <form onSubmit={(e) => void login(e)} noValidate className="space-y-4" lang={locale}>
      <InputField label={t("pubform.guest.email")} value={email} onChange={setEmail} required autoComplete="email" />
      <InputField label={t("pubform.guest.code")} value={code} onChange={setCode} required autoComplete="one-time-code" placeholder="XXXX-XXXX" />
      {error && <Alert>{error}</Alert>}
      {sent && (
        <p role="status" className="text-sm text-success">
          {t("pubform.guest.sent")}
        </p>
      )}
      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" variant="primary" busy={busy} disabled={!email.trim() || !code.trim()}>
          {t("pubform.guest.enter")}
        </Button>
        {canSend && <Button onClick={() => void send()}>{t("pubform.guest.send")}</Button>}
      </div>
    </form>
  );
}
