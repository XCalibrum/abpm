// SPDX-License-Identifier: LicenseRef-ABPM
import { Info } from "lucide-react";
import { useEffect, useState } from "react";
import { Alert, Button, Card } from "@/modules/design_system";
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
}

interface About {
  version: string;
  licensor: string;
  noncommercial: string;
  commercial_price_eur_year: number;
  portal_url: string;
  history?: Change[];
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

/** „O programie”: wersja z historią zmian, aktualizacja z GitHuba, właściciel praw i warunki licencji. */
export function AboutCard() {
  const t = useT();
  const lang = useLocale();
  const [about, setAbout] = useState<About | null>(null);
  const [update, setUpdate] = useState<UpdateInfo | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [all, setAll] = useState(false);
  const run = async (apply: boolean) => {
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      if (apply) {
        const r = await api<{ to: string }>("/update", { method: "POST" });
        setUpdate(null);
        setMessage(t("settings.about.updated", { version: r.to }));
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
  if (!about) return null;
  return (
    <Card title={t("settings.about")} icon={Info}>
      <p className="text-sm">{t("settings.about.version", { version: about.version, licensor: about.licensor })}</p>
      {about.history && about.history.length > 0 && (
        <details open={all} onToggle={(e) => setAll(e.currentTarget.open)}>
          <summary className="cursor-pointer text-sm">{t("settings.about.history")}</summary>
          <Changes items={about.history} lang={lang} />
        </details>
      )}
      <div className="flex flex-wrap items-center gap-2">
        <Button onClick={() => void run(false)} disabled={busy}>
          {t("settings.about.check")}
        </Button>
        {update?.available && update.source_install && (
          <Button variant="primary" onClick={() => void run(true)} disabled={busy}>
            {t("settings.about.update", { version: update.latest })}
          </Button>
        )}
      </div>
      {update?.available && (
        <>
          <p className="text-sm">{t("settings.about.available", { version: update.latest })}</p>
          <Changes items={update.changes} lang={lang} />
          {!update.source_install && <p className="text-sm text-muted">{t("settings.about.not_source")}</p>}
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
    </Card>
  );
}
