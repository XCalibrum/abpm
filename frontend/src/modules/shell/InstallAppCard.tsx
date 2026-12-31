// SPDX-License-Identifier: LicenseRef-ABPM
import { AppWindow, ArrowRight, Check, Download, Share, SquarePlus } from "lucide-react";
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

const XBPM_ICON = "/icons/maskable-192.png";
const DESKTOP_ICON = "/desktop/icons/icon-192.png";

/** Jedna aplikacja do zainstalowania: jej ikona, nazwa i to, co można z nią zrobić. */
function AppRow({ icon, name, children }: { icon: string; name: string; children: ReactNode }) {
  return (
    <div className="flex items-start gap-4">
      <img src={icon} alt="" width={56} height={56} className="h-14 w-14 shrink-0 rounded-2xl border border-border shadow-md" />
      <div className="flex min-w-0 flex-1 flex-col items-start gap-2">
        <p className="text-sm font-medium">{name}</p>
        {children}
      </div>
    </div>
  );
}

/** Cały kafel jest odnośnikiem do XBPM Desktop, w kolorach jego ikony (takich samych w jasnym i ciemnym motywie). */
function DesktopTile({ action, text, newTab }: { action: string; text: string; newTab?: boolean }) {
  return (
    <a
      href="/desktop/"
      {...(newTab ? { target: "_blank", rel: "noopener" } : {})}
      aria-label={action}
      className="group flex w-full max-w-md items-center gap-4 rounded-2xl bg-gradient-to-br from-[#0b2440] to-[#0f4a55] p-4 text-white shadow-md transition hover:-translate-y-0.5 hover:shadow-lg"
    >
      <img src={DESKTOP_ICON} alt="" width={72} height={72} className="h-[4.5rem] w-[4.5rem] shrink-0" />
      <span className="flex min-w-0 flex-col items-start gap-1">
        <span className="text-base font-semibold">XBPM Desktop</span>
        <span className="text-xs text-white/75">{text}</span>
        <span className="mt-1 inline-flex items-center gap-1.5 rounded-full bg-[#4fe0cc] px-3 py-1 text-xs font-semibold text-[#06222e]">
          {action}
          <ArrowRight size={14} aria-hidden className="transition group-hover:translate-x-0.5" />
        </span>
      </span>
    </a>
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
        <div className="space-y-3">
          <DesktopTile action={t("pwa.phone.install")} text={t("pwa.desktop.text")} />
          {pwa.platform === "ios-other" && <Alert>{t("pwa.ios.other")}</Alert>}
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
    body = <p className="text-sm text-muted">{t(pwa.platform === "android" ? "pwa.manual.android" : "pwa.manual.desktop")}</p>;
  }

  return (
    <Card title={t("pwa.title")} icon={AppWindow} collapseKey="pwa-install">
      <div className="space-y-4">
        <AppRow icon={XBPM_ICON} name="XBPM">
          {body}
        </AppRow>
        <DesktopTile action={t("pwa.desktop.open")} text={t("pwa.desktop.text")} newTab />
      </div>
    </Card>
  );
}
