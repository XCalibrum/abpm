// SPDX-License-Identifier: LicenseRef-ABPM
import { useState, type FormEvent } from "react";
import { Alert, Button, Card, InputField } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { useCurrentUser } from "./CurrentUser";

/** Pierwsze logowanie hasłem nadanym przez administratora: dopóki nie ma własnego hasła, aplikacja jest zamknięta. */
export function ForcedPasswordPage() {
  const t = useT();
  const { refresh, logout } = useCurrentUser();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [repeat, setRepeat] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (next !== repeat) return setError(t("user.password_mismatch"));
    setBusy(true);
    setError(null);
    try {
      await api("/auth/password", { method: "POST", body: { current_password: current, new_password: next } });
      await refresh();
    } catch (err) {
      setError(humanMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="grid min-h-screen place-items-center p-4">
      <div className="w-full max-w-sm">
        <Card title={t("user.must_change")}>
          <form onSubmit={submit} className="space-y-3">
            <InputField label={t("user.current_password")} value={current} onChange={setCurrent} type="password" autoComplete="current-password" required />
            <InputField label={t("user.new_password")} value={next} onChange={setNext} type="password" autoComplete="new-password" required />
            <InputField label={t("user.repeat_password")} value={repeat} onChange={setRepeat} type="password" autoComplete="new-password" required />
            {error && <Alert>{error}</Alert>}
            <div className="flex justify-between gap-2">
              <Button variant="ghost" onClick={() => void logout()}>
                {t("shell.logout")}
              </Button>
              <Button type="submit" variant="primary" busy={busy}>
                {t("user.change_password")}
              </Button>
            </div>
          </form>
        </Card>
      </div>
    </main>
  );
}
