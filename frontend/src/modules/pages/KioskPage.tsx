// SPDX-License-Identifier: LicenseRef-ABPM
/** Kiosk (`/kiosk/:kid/`): jedna strona na tablecie, bez menu i bez wyjścia do reszty XBPM. Dostęp daje token
 *  urządzenia w ciasteczku (parowanie jednorazowym kodem). Po bezczynności wraca na start, sama odświeża dane, a
 *  po utracie sieci czeka i wraca. */
import { Download } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent, type MouseEvent } from "react";
import { useLocation, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { Alert, Button, Card, InputField, NoAiAssist, ProgressIndicator } from "@/modules/design_system";
import { LocaleSwitcher } from "@/modules/shell/LocaleSwitcher";
import { api, ApiError, humanMessage, UNREACHABLE_EVENT } from "@/shared/api";
import { useLocale, useT } from "@/shared/i18n";
import { applyKioskHead, kioskManifest, registerKioskWorker } from "@/shared/kioskHead";
import { useInstall } from "@/shared/pwa";
import { KioskHelp } from "./kioskHelp";
import { kioskPages, PageApiContext } from "./pageApi";
import { forgetGuest, GuestGate } from "@/modules/shell/GuestGate";
import { GuestBar, useGuestSession } from "./guestPage";
import { PublicContent, type PublicView } from "./PublicPage";

export interface DeviceSettings {
  name: string;
  idle_seconds: number;
  refresh_seconds: number;
}
type KioskView = PublicView & { device?: DeviceSettings };

/** jak często pytamy serwer, czy urządzenie nadal ma dostęp i czy strona się zmieniła */
export const HEARTBEAT_SECONDS = 20;
/** jak często sprawdzamy, czy sieć wróciła */
export const RETRY_MS = 4000;
/** dane odświeżamy dopiero, gdy nikt nie dotyka ekranu od tylu sekund */
const QUIET_SECONDS = 10;

/** `#kod=ABCD-EFGH` z linku albo kodu QR */
export const codeFromHash = (hash: string) => /^#kod=([A-Za-z0-9-]{4,12})$/.exec(hash)?.[1]?.toUpperCase() ?? "";

/** Czy kliknięcie w odnośnik wolno przepuścić: tylko adresy tego kiosku, w tym samym oknie. */
export function staysInKiosk(anchor: HTMLAnchorElement, slug: string): boolean {
  const url = new URL(anchor.href, window.location.href);
  return url.origin === window.location.origin && url.pathname.startsWith(`/kiosk/${slug}/`) && anchor.target !== "_blank" && !anchor.hasAttribute("download");
}

function useApp(slug: string) {
  const [app, setApp] = useState<{ name: string; icon: string } | null>(null);
  useEffect(() => {
    applyKioskHead(slug);
    registerKioskWorker();
    let alive = true;
    let timer = 0;
    const read = () =>
      fetch(kioskManifest(slug))
        .then((r) => (r.ok ? (r.json() as Promise<{ name: string; icons: { src: string }[] }>) : Promise.reject(new Error(String(r.status)))))
        .then(
          (m) => {
            if (!alive) return;
            const found = { name: m.name, icon: m.icons[m.icons.length - 1]?.src ?? "" };
            applyKioskHead(slug, found);
            setApp(found);
          },
          () => {
            if (alive) timer = window.setTimeout(() => void read(), RETRY_MS);
          },
        );
    void read();
    return () => {
      alive = false;
      window.clearTimeout(timer);
    };
  }, [slug]);
  return app;
}

function Pairing({ slug, app, code: fromLink, onPaired }: { slug: string; app: { name: string; icon: string } | null; code: string; onPaired: () => void }) {
  const t = useT();
  const navigate = useNavigate();
  const install = useInstall();
  const [code, setCode] = useState(fromLink);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // na iPadzie zainstalowana aplikacja ma osobne ciasteczka, więc kod zużyty w Safari by przepadł
  const iosTab = install.platform.startsWith("ios") && !install.installed && !!fromLink;
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const found = await api<{ slug: string }>("/kiosk/pair", { method: "POST", body: { code } });
      if (found.slug !== slug) navigate(`/kiosk/${found.slug}/`, { replace: true });
      else onPaired();
    } catch (err) {
      setError(humanMessage(err));
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="mx-auto w-full max-w-md space-y-4">
      {app && (
        <div className="flex flex-col items-center gap-2 text-center">
          {app.icon && <img src={app.icon} alt="" width={96} height={96} className="rounded-2xl" />}
          <h1 className="break-words text-xl font-semibold">{app.name}</h1>
        </div>
      )}
      <Card title={t("kiosk.pair.title")} collapseKey="page.kiosk.pair">
        <form onSubmit={(e) => void submit(e)} className="space-y-3">
          {iosTab && <Alert>{t("kiosk.pair.ios_first", { code: fromLink })}</Alert>}
          <InputField label={t("kiosk.pair.code")} value={code} onChange={(v) => setCode(v.toUpperCase())} placeholder="ABCD-EFGH" maxLength={12} required />
          {error && <Alert>{error}</Alert>}
          {busy && <ProgressIndicator active step={t("kiosk.pair.busy")} />}
          <div className="flex flex-wrap items-center gap-2">
            <Button type="submit" variant={iosTab ? "ghost" : "primary"} busy={busy}>
              {t(iosTab ? "kiosk.pair.here" : "kiosk.pair.button")}
            </Button>
            {install.canPrompt && !install.installed && (
              <Button onClick={() => void install.install()}>
                <Download size={14} aria-hidden />
                {t("kiosk.install")}
              </Button>
            )}
          </div>
        </form>
      </Card>
      {!install.installed && <KioskHelp />}
    </div>
  );
}

export function KioskPage() {
  const t = useT();
  const locale = useLocale();
  const navigate = useNavigate();
  const location = useLocation();
  const { kid = "", pageId = "" } = useParams();
  const [search] = useSearchParams();
  const app = useApp(kid);
  const install = useInstall();
  const pages = useMemo(() => kioskPages(kid), [kid]);
  // kod z linku zostaje tylko w pamięci, znika z adresu od razu
  const [code] = useState(() => codeFromHash(location.hash));
  useEffect(() => {
    if (location.hash) navigate({ pathname: location.pathname, search: location.search }, { replace: true });
  }, [location.hash, location.pathname, location.search, navigate]);

  const key = `${kid}/${pageId}/${locale}`;
  const [found, setFound] = useState<{ key: string; view: KioskView } | null>(null);
  const [device, setDevice] = useState<DeviceSettings | null>(null);
  const [unpaired, setUnpaired] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [offline, setOffline] = useState(false);
  /** rośnie, gdy trzeba zbudować ekran od nowa (powrót na start, koniec przerwy w sieci) */
  const [epoch, setEpoch] = useState(0);
  const [tick, setTick] = useState(0);
  const activity = useRef({ at: Date.now(), dirty: false });
  const wasOffline = useRef(false);
  const current = useRef(key);
  current.current = key;

  const prefix = `/kiosk/${kid}`;
  const sessionKey = `kiosk-${kid}`;
  const session = useGuestSession(prefix, sessionKey);
  const reloadGuest = session.reload;
  const load = useCallback(async () => {
    const lang = `?lang=${encodeURIComponent(locale)}`;
    try {
      const root = await api<KioskView>(`/kiosk/${kid}${lang}`);
      const view = pageId && !root.needs_guest ? await api<KioskView>(`${pages.base(pageId)}${lang}`) : root;
      if (current.current !== `${kid}/${pageId}/${locale}`) return;
      setDevice((old) => (JSON.stringify(old) === JSON.stringify(root.device) ? old : (root.device ?? null)));
      // bez zmian zostaje ten sam obiekt, więc ekran nie mruga
      setFound((old) => (old && old.key === current.current && JSON.stringify(old.view) === JSON.stringify(view) ? old : { key: current.current, view }));
      setUnpaired(false);
      setProblem(null);
      setOffline(false);
      if (wasOffline.current) {
        wasOffline.current = false;
        setTick((v) => v + 1);
        if (!activity.current.dirty) setEpoch((v) => v + 1);
      }
    } catch (e) {
      const error = e as ApiError;
      if (error.code === "network") {
        wasOffline.current = true;
        setOffline(true);
        return;
      }
      setOffline(false);
      if (error.code === "kiosk.unpaired") {
        // odwołane urządzenie od razu przestaje pokazywać cokolwiek
        setFound(null);
        setUnpaired(true);
      } else if (error.status === 404 && pageId) navigate(`/kiosk/${kid}/`, { replace: true });
      else {
        setFound(null);
        setProblem(humanMessage(e));
      }
    }
  }, [kid, pageId, locale, pages, navigate]);

  useEffect(() => {
    void load();
  }, [load, session.version]);

  // ciasteczko urządzenia żyje najwyżej 400 dni, więc odnawiamy je przy każdym starcie
  const paired = device !== null && !unpaired;
  useEffect(() => {
    if (paired) void api(`/kiosk/${kid}/session`).catch(() => undefined);
  }, [kid, paired]);

  useEffect(() => {
    const lost = () => {
      wasOffline.current = true;
      setOffline(true);
    };
    const back = () => void load();
    window.addEventListener(UNREACHABLE_EVENT, lost);
    window.addEventListener("offline", lost);
    window.addEventListener("online", back);
    return () => {
      window.removeEventListener(UNREACHABLE_EVENT, lost);
      window.removeEventListener("offline", lost);
      window.removeEventListener("online", back);
    };
  }, [load]);

  useEffect(() => {
    if (!offline && (found?.key === key || unpaired)) return;
    // bez sieci, z błędem albo bez widoku próbujemy dalej sami
    const timer = window.setInterval(() => void load(), RETRY_MS);
    return () => window.clearInterval(timer);
  }, [offline, found, key, unpaired, load]);

  useEffect(() => {
    const touch = () => {
      activity.current = { at: Date.now(), dirty: true };
    };
    const events = ["pointerdown", "keydown", "input", "wheel", "touchmove"] as const;
    events.forEach((name) => window.addEventListener(name, touch, { capture: true, passive: true }));
    return () => events.forEach((name) => window.removeEventListener(name, touch, { capture: true }));
  }, []);

  const searching = search.toString();
  useEffect(() => {
    if (!device) return;
    let beat = Date.now();
    let data = Date.now();
    const timer = window.setInterval(() => {
      const now = Date.now();
      // film z dźwiękiem, który ktoś ogląda, to też korzystanie z tabletu
      if ([...document.querySelectorAll("video")].some((v) => !v.paused && !v.muted)) activity.current.at = now;
      const quiet = (now - activity.current.at) / 1000;
      if (device.idle_seconds > 0 && activity.current.dirty && quiet >= device.idle_seconds) {
        activity.current.dirty = false;
        // tablet jest wspólny: po bezczynności gość zostaje wylogowany
        forgetGuest(sessionKey);
        reloadGuest();
        if (pageId || searching) navigate(`/kiosk/${kid}/`, { replace: true });
        // najpierw czysty adres, potem nowy ekran, żeby nie zbudował się jeszcze ze starym wyborem
        window.setTimeout(() => {
          setEpoch((v) => v + 1);
          setTick((v) => v + 1);
          window.scrollTo(0, 0);
        }, 50);
      }
      if (now - beat >= Math.min(device.refresh_seconds, HEARTBEAT_SECONDS) * 1000) {
        beat = now;
        void load();
      }
      if (now - data >= device.refresh_seconds * 1000 && quiet >= Math.min(QUIET_SECONDS, device.idle_seconds || QUIET_SECONDS)) {
        data = now;
        setTick((v) => v + 1);
      }
    }, 1000);
    return () => window.clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [device, kid, pageId, searching, load, navigate, sessionKey]);

  const guard = (e: MouseEvent) => {
    const anchor = (e.target as HTMLElement).closest?.("a");
    if (anchor && !staysInKiosk(anchor, kid)) {
      e.preventDefault();
      e.stopPropagation();
    }
  };

  const view = found?.key === key ? found.view : null;
  return (
    <div className="min-h-screen bg-bg p-3 sm:p-5" onClickCapture={guard} onAuxClickCapture={guard} onContextMenu={(e) => e.preventDefault()}>
      <div className="mx-auto w-full max-w-6xl space-y-4">
        {unpaired ? (
          <Pairing slug={kid} app={app} code={code} onPaired={() => void load()} />
        ) : (
          <main className="space-y-4">
            {problem && <Alert>{problem}</Alert>}
            {!view && !problem && <ProgressIndicator active step={t("pages.loading")} />}
            {view?.needs_guest && (
              <div className="mx-auto w-full max-w-sm">
                <Card title={view.name} collapseKey="page.kiosk.guest">
                  <GuestGate base={prefix} token={sessionKey} canSend={Boolean(view.can_send)} onLogin={session.reload} />
                </Card>
              </div>
            )}
            {view?.guest && <GuestBar prefix={prefix} sessionKey={sessionKey} guest={view.guest} onLogout={session.reload} />}
            {view?.page && (
              <PageApiContext.Provider value={pages}>
                <NoAiAssist>
                  <PublicContent key={epoch} view={{ ...view, page: view.page }} refresh={tick} />
                </NoAiAssist>
              </PageApiContext.Provider>
            )}
            <footer className="flex flex-wrap items-center justify-between gap-3 pt-2">
              <LocaleSwitcher inline />
              {!install.installed && <KioskHelp />}
            </footer>
          </main>
        )}
      </div>
      {offline && (
        <div role="alert" className="fixed inset-0 flex flex-col items-center justify-center gap-4 bg-bg/95 p-6 text-center" style={{ zIndex: 10000 }}>
          <p className="max-w-md text-lg font-semibold">{t("kiosk.offline")}</p>
          <ProgressIndicator active step={t("kiosk.reconnecting")} />
        </div>
      )}
    </div>
  );
}
