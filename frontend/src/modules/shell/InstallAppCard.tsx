// SPDX-License-Identifier: LicenseRef-ABPM
import { AppWindow, Check, Download, EllipsisVertical, Share, SquarePlus } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Alert, Button, Card } from "@/modules/design_system";
import { useT } from "@/shared/i18n";
import { useInstall } from "@/shared/pwa";

function Step({ n, icon, title, hint }: { n: number; icon: ReactNode; title: string; hint: string }) {
  return (
    <li className="flex items-start gap-3">
      <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-accent/10 text-accent" aria-hidden>
        {icon}
      </span>
      <span className="min-w-0">
        <span className="block text-sm font-medium">
          {n}. {title}
        </span>
        <span className="block text-xs text-muted">{hint}</span>
      </span>
    </li>
  );
}

/** Podgląd ikony tak, jak pojawi się na ekranie głównym (zaokrąglony kafelek z nazwą). */
function IconPreview({ label, name = "XBPM" }: { label: string; name?: string }) {
  return (
    <figure className="flex shrink-0 flex-col items-center gap-1" aria-label={label}>
      <img src="/icons/maskable-192.png" alt="" width={64} height={64} className="h-16 w-16 rounded-[1.1rem] border border-border shadow-md" />
      <figcaption className="text-xs">{name}</figcaption>
    </figure>
  );
}

/** Instalacja XBPM jako aplikacji (PWA): przycisk tam, gdzie przeglądarka go daje, inaczej kroki dla danego systemu. */
export function InstallAppCard() {
  const t = useT();
  const pwa = useInstall();
  const [result, setResult] = useState<"done" | "declined" | null>(null);
  const [busy, setBusy] = useState(false);

  const install = async () => {
    setBusy(true);
    try {
      setResult((await pwa.install()) ? "done" : "declined");
    } finally {
      setBusy(false);
    }
  };

  // Na telefonie instalujemy XBPM Desktop, nie sam XBPM: instalacja dzieje się na stronie /desktop/.
  if (pwa.platform !== "desktop" && !pwa.installed) {
    return (
      <Card title={t("pwa.title")} icon={AppWindow} collapseKey="pwa-install">
        <div className="flex flex-wrap items-start gap-4">
          <IconPreview label={t("pwa.preview")} name="XBPM Desktop" />
          <div className="min-w-0 flex-1 space-y-3">
            <p className="text-sm text-muted">{t("pwa.phone.lead")}</p>
            <a
              href="/desktop/"
              className="inline-flex items-center justify-center gap-2 rounded-md bg-accent px-3 py-1.5 text-sm font-medium text-white"
            >
              <Download size={16} aria-hidden /> {t("pwa.phone.install")}
            </a>
            {pwa.platform === "ios-other" && <Alert>{t("pwa.ios.other")}</Alert>}
          </div>
        </div>
      </Card>
    );
  }

  let body: ReactNode;
  if (pwa.installed || result === "done") {
    body = (
      <p className="flex items-center gap-2 text-sm" role="status">
        <Check size={16} className="text-success" aria-hidden />
        {t(result === "done" ? "pwa.done" : "pwa.installed")}
      </p>
    );
  } else if (pwa.canPrompt) {
    body = (
      <div className="space-y-2">
        <Button onClick={() => void install()} disabled={busy}>
          <Download size={16} aria-hidden /> {t(busy ? "pwa.installing" : "pwa.install")}
        </Button>
        {result === "declined" && <p className="text-xs text-muted">{t("pwa.declined")}</p>}
      </div>
    );
  } else if (pwa.platform === "ios-safari") {
    body = (
      <ol className="space-y-3">
        <Step n={1} icon={<Share size={18} />} title={t("pwa.ios.step1")} hint={t("pwa.ios.step1.hint")} />
        <Step n={2} icon={<SquarePlus size={18} />} title={t("pwa.ios.step2")} hint={t("pwa.ios.step2.hint")} />
        <Step n={3} icon={<Check size={18} />} title={t("pwa.ios.step3")} hint={t("pwa.ios.step3.hint")} />
      </ol>
    );
  } else if (pwa.platform === "ios-other") {
    body = <Alert>{t("pwa.ios.other")}</Alert>;
  } else {
    body = (
      <div className="flex items-start gap-3 text-sm">
        <EllipsisVertical size={18} className="mt-0.5 shrink-0 text-muted" aria-hidden />
        <div>
          <p className="font-medium">{t("pwa.manual.title")}</p>
          <p className="text-xs text-muted">{t(pwa.platform === "android" ? "pwa.manual.android" : "pwa.manual.desktop")}</p>
        </div>
      </div>
    );
  }

  return (
    <Card title={t("pwa.title")} icon={AppWindow} collapseKey="pwa-install">
      <div className="flex flex-wrap items-start gap-4">
        <IconPreview label={t("pwa.preview")} />
        <div className="min-w-0 flex-1 space-y-3">
          <p className="text-sm text-muted">{t("pwa.lead")}</p>
          {body}
        </div>
      </div>
      <div className="mt-4 border-t border-border pt-3">
        <p className="text-sm font-medium">{t("pwa.desktop.title")}</p>
        <p className="mb-2 text-xs text-muted">{t("pwa.desktop.text")}</p>
        <a
          href="/desktop/"
          target="_blank"
          rel="noopener"
          className="inline-flex items-center justify-center gap-2 rounded-md border border-border px-3 py-1.5 text-sm font-medium"
        >
          {t("pwa.desktop.open")}
        </a>
      </div>
    </Card>
  );
}
