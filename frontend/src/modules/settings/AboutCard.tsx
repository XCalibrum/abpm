// SPDX-License-Identifier: LicenseRef-ABPM
import { Server } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { Alert, Button, Card } from "@/modules/design_system";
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

const POLL_MS = 5000;
const POLL_LIMIT = 180;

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
  const [all, setAll] = useState(false);
  const [restarting, setRestarting] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);
  // aktualizacja z instalatora zatrzymuje aplikację: czekamy aż wstanie i odświeżamy stronę
  const waitForRestart = (version: string) => {
    setRestarting(true);
    let down = false;
    let tries = 0;
    const timer = window.setInterval(() => {
      tries += 1;
      api<About>("/about").then(
        (a) => {
          if (down || a.version !== version) {
            window.clearInterval(timer);
            window.location.reload();
          }
        },
        () => {
          down = true;
        },
      );
      if (tries >= POLL_LIMIT) {
        window.clearInterval(timer);
        setRestarting(false);
        setError(t("settings.about.restart_timeout"));
      }
    }, POLL_MS);
  };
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
  const run = async (apply: boolean) => {
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      if (apply) {
        const r = await api<{ to: string; restarting?: boolean }>("/update", { method: "POST" });
        setUpdate(null);
        if (r.restarting) {
          setMessage(t("settings.about.restarting"));
          waitForRestart(about?.version ?? "");
        } else setMessage(t("settings.about.updated", { version: r.to }));
      } else {
        const r = await api<UpdateInfo>("/update");
        setUpdate(r);
        if (!r.available) setMessage(t("settings.about.up_to_date"));
      }
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };
  useEffect(() => {
    api<About>("/about").then(setAbout, () => setAbout(null));
  }, []);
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
        <Button onClick={() => void run(false)} disabled={busy || restarting}>
          {t("settings.about.check")}
        </Button>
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
          <Button variant="primary" onClick={() => void run(true)} disabled={busy || restarting}>
            {t("settings.about.update", { version: update.latest })}
          </Button>
        )}
      </div>
      {update?.available && (
        <>
          <p className="text-sm">{t("settings.about.available", { version: update.latest })}</p>
          <Changes items={update.changes} lang={lang} />
          {!update.source_install && !update.installer && <p className="text-sm text-muted">{t("settings.about.not_source")}</p>}
        </>
      )}
      {message && <p className="text-sm">{message}</p>}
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
