// SPDX-License-Identifier: LicenseRef-ABPM
import { Check, ShieldCheck } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { useLocation } from "react-router-dom";
import { Alert, Button, Card, InfoTip, ProgressIndicator } from "@/modules/design_system";
import { LoginOctopus, OceanBackdrop } from "@/modules/shell";
import { api, humanMessage } from "@/shared/api";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import { DroneBattle } from "@/shared/drones";
import { useLook } from "@/shared/look";
import { NeuralOctopus } from "@/shared/NeuralOctopus";
import { appName } from "./appName";

/** parametry żądania autoryzacji OAuth przekazywane serwerowi bez zmian */
const PARAMS = ["client_id", "redirect_uri", "response_type", "scope", "state", "code_challenge", "code_challenge_method"] as const;

interface ConsentInfo {
  client: { id: string; name: string };
  scopes: { key: string; label: string }[];
  user: { username: string; display_name: string };
  redirect_host: string;
}

type Answer = ConsentInfo | { redirect: string };

/** Przejście do aplikacji (adres zwrotny sprawdził serwer). Osobna funkcja, żeby testy mogły ją podmienić. */
export const leave = { to: (url: string) => window.location.assign(url) };

/**
 * Ekran zgody `/oauth/authorize` (OAuth 2.0 z PKCE): zalogowana osoba widzi nazwę aplikacji i to, co aplikacja
 * będzie mogła zrobić. „Zezwól” albo „Odmów” wraca do aplikacji na adres, który zna serwer. Nieznana aplikacja albo
 * obcy adres powrotu kończą się komunikatem tutaj, bez przekierowania.
 */
export function ConsentPage() {
  const t = useT();
  const look = useLook();
  // poza stylem morskim ekran zgody ma ciemne, „techniczne” tło zamiast oceanu
  const neuro = look !== "sea";
  const { search } = useLocation();
  const body = useMemo(() => {
    const q = new URLSearchParams(search);
    return Object.fromEntries(PARAMS.map((k) => [k, q.get(k) ?? ""]));
  }, [search]);
  const [info, setInfo] = useState<ConsentInfo | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [leaving, setLeaving] = useState(false);
  const [busy, setBusy] = useState(false);

  const go = (url: string) => {
    setLeaving(true);
    leave.to(url);
  };

  useEffect(() => {
    api<Answer>("/ext/oauth/request", { method: "POST", body }).then(
      (r) => ("redirect" in r ? go(r.redirect) : setInfo(r)),
      (e: unknown) => setError(humanMessage(e)),
    );
  }, [body]);

  const answer = async (approve: boolean) => {
    setBusy(true);
    try {
      go((await api<{ redirect: string }>("/ext/oauth/authorize", { method: "POST", body: { ...body, approve } })).redirect);
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className={cn("relative grid min-h-screen place-items-center overflow-hidden p-4", neuro && "bg-bg")} data-testid={neuro ? "consent-neuro" : undefined}>
      {neuro ? (
        <>
          <span aria-hidden className="lc-blob -left-24 -top-24 h-96 w-96 bg-accent" />
          <span aria-hidden className="lc-blob -bottom-32 right-0 h-[28rem] w-[28rem] bg-accent" style={{ animationDelay: "-6s", opacity: 0.3 }} />
          {look === "drones" ? <DroneBattle className="pointer-events-none absolute inset-0" /> : <NeuralOctopus className="pointer-events-none absolute inset-0 h-full w-full opacity-70" energy={error ? 0.16 : 0.22} tone={error ? "hit" : "normal"} />}
        </>
      ) : (
        <>
          <OceanBackdrop ships={false} />
          <div aria-hidden className="login-halo pointer-events-none absolute left-1/2 top-1/2 h-[34rem] w-[34rem] -translate-x-1/2 -translate-y-1/2 rounded-full" />
        </>
      )}
      <div className="login-rise relative z-10 w-full max-w-md">
        {!neuro && <LoginOctopus mood={error ? "oops" : "idle"} realistic className="absolute left-0 top-0 w-48 -translate-y-full" />}
        <Card title={t("oauth.title")} icon={ShieldCheck} className={neuro ? "lc-card shadow-lg" : "login-paper text-text shadow-[0_6px_16px_rgb(0_0_0/0.25)]"}>
          {error && <Alert>{error}</Alert>}
          {leaving && <p role="status" className="text-sm">{t("oauth.returning")}</p>}
          {!error && !leaving && !info && <ProgressIndicator active />}
          {info && !leaving && (
            <div className="space-y-4">
              <h1 className="text-lg font-semibold">{t("oauth.asks", { app: appName(t, info.client.id, info.client.name) })}</h1>
              <p className="text-sm text-muted">{t("oauth.as_user", { name: info.user.display_name || info.user.username })}</p>
              <div>
                <p className="flex items-center gap-1 text-sm font-medium">
                  {t("oauth.will")}
                  <InfoTip text={t("oauth.revoke_info")} />
                </p>
                <ul className="mt-2 space-y-1.5">
                  {info.scopes.map((s) => (
                    <li key={s.key} className="flex items-start gap-2 text-sm">
                      <Check size={14} aria-hidden className="mt-0.5 shrink-0 text-accent" />
                      {t(`oauth.scope.${s.key}`)}
                    </li>
                  ))}
                </ul>
              </div>
              <p className="break-words text-xs text-muted">{t("oauth.redirect", { host: info.redirect_host })}</p>
              <div className="flex justify-end gap-2">
                <Button variant="secondary" disabled={busy} onClick={() => void answer(false)}>
                  {t("oauth.deny")}
                </Button>
                <Button disabled={busy} onClick={() => void answer(true)}>
                  {t("oauth.allow")}
                </Button>
              </div>
            </div>
          )}
        </Card>
      </div>
    </main>
  );
}
