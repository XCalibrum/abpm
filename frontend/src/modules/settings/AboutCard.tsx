// SPDX-License-Identifier: LicenseRef-ABPM
import { Server } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { Alert, Button, Card, ProgressIndicator } from "@/modules/design_system";
import { useCurrentUser } from "@/modules/shell/CurrentUser";
import { api, humanMessage } from "@/shared/api";
import { useLocale, useT } from "@/shared/i18n";

interface Change {
  version: string;
  date: string;
  pl: string;
  en: string;
}

interface UpdateInfo {
  current: string;
  latest: string;
  available: boolean;
  changes: Change[];
  source_install: boolean;
  installer?: boolean;
}

interface About {
  version: string;
  licensor: string;
  noncommercial: string;
  commercial_price_eur_year: number;
  portal_url: string;
  history?: Change[];
  installer?: boolean;
}

function Changes({ items, lang }: { items: Change[]; lang: string }) {
  return (
    <ul className="space-y-1 text-sm">
      {items.map((c) => (
        <li key={c.version}>
          <span className="font-medium">{c.version}</span> <span className="text-muted">({c.date})</span>: {lang === "pl" ? c.pl : c.en}
        </li>
      ))}
    </ul>
  );
}

const POLL_MS = 2000;
const POLL_LIMIT = 450;

/** Etap i wynik aktualizacji zapisywane przez instalator. Starsza wersja instalatora ich nie zapisuje (`idle`). */
interface UpdateStatus {
  state: "idle" | "running" | "done" | "failed";
  step?: string;
  code?: string;
  detail?: string;
  min?: string;
  current?: string;
}

const STEPS = ["start", "download", "extract", "node", "stopping", "install", "restore"];
const FAILURES = ["node_old", "needs_internet", "bundle_mismatch", "not_xbpm", "bad_archive", "install"];

/**
 * Karta „System”: o programie (wersja z historią zmian, aktualizacja z GitHuba, właściciel praw i warunki licencji),
 * a pod spodem `children` (np. stan bazy w widoku zaawansowanym).
 */
export function AboutCard({ children }: { children?: ReactNode }) {
  const t = useT();
  const mayInstall = useCurrentUser().can("server.execute");
  const lang = useLocale();
  // undefined: jeszcze ładuje, null: brak odpowiedzi (karta zostaje z samą resztą treści)
  const [about, setAbout] = useState<About | null | undefined>(undefined);
  const [update, setUpdate] = useState<UpdateInfo | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [checking, setChecking] = useState(true);
  const [checkError, setCheckError] = useState<string | null>(null);
  const [all, setAll] = useState(false);
  const [restarting, setRestarting] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);
  const [step, setStep] = useState("start");
  const timer = useRef<number>();
  // aktualizacja z instalatora zatrzymuje aplikację: pokazujemy etap, czekamy aż wstanie i odświeżamy stronę
  const waitForRestart = (version: string) => {
    setRestarting(true);
    setStep("start");
    let down = false;
    let tries = 0;
    const stop = (problem: string) => {
      window.clearInterval(timer.current);
      setRestarting(false);
      setMessage(null);
      setError(problem);
    };
    window.clearInterval(timer.current);
    timer.current = window.setInterval(() => {
      tries += 1;
      Promise.all([api<About>("/about"), api<UpdateStatus>("/update/status").catch((): UpdateStatus => ({ state: "idle" }))]).then(
        ([a, s]) => {
          if (s.state === "failed") {
            const code = s.code && FAILURES.includes(s.code) ? s.code : "other";
            stop(t(`settings.about.failed.${code}`, { min: s.min ?? "", current: s.current ?? "", detail: s.detail ?? "" }));
          } else if (s.state === "running") {
            if (s.step && STEPS.includes(s.step)) setStep(s.step);
          } else if (down || s.state === "done" || a.version !== version) {
            window.clearInterval(timer.current);
            window.location.reload();
          }
        },
        () => {
          down = true;
          setStep("offline");
        },
      );
      if (tries >= POLL_LIMIT) stop(t("settings.about.restart_timeout"));
    }, POLL_MS);
  };
  useEffect(() => () => window.clearInterval(timer.current), []);
  const upload = async (file: File) => {
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const form = new FormData();
      form.append("file", file);
      await api("/update/archive", { method: "POST", body: form });
      setMessage(t("settings.about.restarting"));
      waitForRestart(about?.version ?? "");
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };
  const apply = async () => {
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const r = await api<{ to: string; restarting?: boolean }>("/update", { method: "POST" });
      setUpdate(null);
      if (r.restarting) {
        setMessage(t("settings.about.restarting"));
        waitForRestart(about?.version ?? "");
      } else setMessage(t("settings.about.updated", { version: r.to }));
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };
  useEffect(() => {
    api<About>("/about").then(setAbout, () => setAbout(null));
    // nowszej wersji szukamy sami przy wejściu, bez przycisku
    api<UpdateInfo>("/update")
      .then(setUpdate, (e) => setCheckError(humanMessage(e)))
      .finally(() => setChecking(false));
  }, []);
  // po odświeżeniu strony w trakcie aktualizacji dalej pokazujemy jej etap
  const resumable = Boolean(about?.installer) && mayInstall;
  useEffect(() => {
    if (!resumable) return;
    api<UpdateStatus>("/update/status").then(
      (s) => {
        if (s.state !== "running") return;
        setMessage(t("settings.about.restarting"));
        waitForRestart(about?.version ?? "");
      },
      () => {},
    );
  }, [resumable]); // eslint-disable-line react-hooks/exhaustive-deps
  if (about === undefined) return null;
  if (!about) return <Card title={t("settings.system")} icon={Server} collapseKey="settings-system">{children}</Card>;
  return (
    <Card title={t("settings.system")} icon={Server} collapseKey="settings-system">
      <p className="text-sm">{t("settings.about.version", { version: about.version, licensor: about.licensor })}</p>
      {about.history && about.history.length > 0 && (
        <details open={all} onToggle={(e) => setAll(e.currentTarget.open)}>
          <summary className="cursor-pointer text-sm">{t("settings.about.history")}</summary>
          <Changes items={about.history} lang={lang} />
        </details>
      )}
      <div className="flex flex-wrap items-center gap-2">
        {about.installer && mayInstall && (
          <>
            <input
              ref={fileRef}
              type="file"
              accept=".zip,application/zip"
              className="hidden"
              aria-label={t("settings.about.file")}
              onChange={(e) => {
                const file = e.target.files?.[0];
                e.target.value = "";
                if (file) void upload(file);
              }}
            />
            <Button onClick={() => fileRef.current?.click()} disabled={busy || restarting}>
              {t("settings.about.file")}
            </Button>
          </>
        )}
        {update?.available && mayInstall && (update.source_install || update.installer) && (
          <Button variant="primary" onClick={() => void apply()} disabled={busy || restarting}>
            {t("settings.about.update", { version: update.latest })}
          </Button>
        )}
      </div>
      <ProgressIndicator active={checking} step={t("settings.about.checking")} />
      {update && !update.available && !message && <p className="text-sm">{t("settings.about.up_to_date")}</p>}
      {checkError && <p className="text-sm text-muted">{checkError}</p>}
      {update?.available && (
        <>
          <p className="text-sm">{t("settings.about.available", { version: update.latest })}</p>
          <Changes items={update.changes} lang={lang} />
          {!update.source_install && !update.installer && <p className="text-sm text-muted">{t("settings.about.not_source")}</p>}
        </>
      )}
      {message && <p className="text-sm">{message}</p>}
      <ProgressIndicator active={restarting} step={t(`settings.about.step.${step}`)} />
      {error && <Alert>{error}</Alert>}
      <p className="text-sm text-muted">{t("settings.about.free", { license: about.noncommercial })}</p>
      <p className="text-sm text-muted">{t("settings.about.commercial", { price: about.commercial_price_eur_year })}</p>
      {about.portal_url && (
        <a className="link text-sm" href={about.portal_url} target="_blank" rel="noreferrer">
          {t("settings.about.portal")}
        </a>
      )}
      {children}
    </Card>
  );
}
