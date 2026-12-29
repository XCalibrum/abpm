// SPDX-License-Identifier: LicenseRef-ABPM
/** Strona gościa w paczce na zewnętrznym serwerze: bez sesji i bez reszty XBPM, linki po `#`. */
import { useEffect, useMemo, useState } from "react";
import { useParams } from "react-router-dom";
import { Alert, Card, NoAiAssist, ProgressIndicator } from "@/modules/design_system";
import { GuestGate } from "@/modules/shell/GuestGate";
import { GuestBar, useGuestSession } from "./guestPage";
import { LocaleSwitcher } from "@/modules/shell/LocaleSwitcher";
import { api, ApiError } from "@/shared/api";
import { cn } from "@/shared/cn";
import { useLocale, useT } from "@/shared/i18n";
import { PageApiContext, publicPages } from "./pageApi";
import { PublicContent, type PublicView } from "./PublicPage";
import { SiteExtras } from "./site";
import { isSite } from "./pagesApi";

export function PackagePage({ token }: { token: string }) {
  const t = useT();
  const locale = useLocale();
  const { pageId = "" } = useParams();
  const [found, setFound] = useState<{ key: string; view: PublicView } | null>(null);
  const [missing, setMissing] = useState(false);
  const pages = useMemo(() => publicPages(token, ""), [token]);
  const prefix = `/public-pages/${token}`;
  const session = useGuestSession(prefix, token);
  useEffect(() => {
    setMissing(false);
    const path = pageId ? pages.base(pageId) : `/public-pages/${token}`;
    const get = (from: string) => api<PublicView>(`${from}?lang=${encodeURIComponent(locale)}`);
    get(path)
      .catch((e: unknown) => (e instanceof ApiError && e.code === "guests.required" ? get(`/public-pages/${token}`) : Promise.reject(e)))
      .then(
        (view) => setFound({ key: pageId, view }),
        () => setMissing(true),
      );
  }, [token, pageId, locale, pages, session.version]);
  const view = found?.key === pageId ? found.view : null;
  useEffect(() => {
    if (view?.name) document.title = view.name;
  }, [view?.name]);
  const site = !!view?.page && isSite(view.page.components);
  const hasNav = !!view?.page?.components.some((c) => c.type === "navbar");
  return (
    <div className={cn("min-h-screen bg-bg", !site && "p-3 sm:p-6")}>
      <div className={site ? "w-full" : "mx-auto w-full max-w-6xl space-y-4"}>
        {!hasNav && (
          <div className={cn("flex justify-end", site && "px-4 pt-2")}>
            <LocaleSwitcher inline />
          </div>
        )}
        <main className="space-y-4">
          {(missing || view?.needs_login) && <Alert>{t("pages.package.unavailable")}</Alert>}
          {!view && !missing && <ProgressIndicator active step={t("pages.loading")} />}
          {!missing && view?.needs_guest && (
            <div className="mx-auto w-full max-w-sm">
              <Card title={view.name} collapseKey="page.public.guest">
                <GuestGate base={prefix} token={token} canSend={Boolean(view.can_send)} onLogin={session.reload} />
              </Card>
            </div>
          )}
          {!missing && view?.guest && <GuestBar prefix={prefix} sessionKey={token} guest={view.guest} onLogout={session.reload} />}
          {!missing && view?.page && (
            <PageApiContext.Provider value={pages}>
              <NoAiAssist>
                <SiteExtras.Provider value={{ extra: <LocaleSwitcher inline /> }}>
                  <PublicContent view={{ ...view, page: view.page }} />
                </SiteExtras.Provider>
              </NoAiAssist>
            </PageApiContext.Provider>
          )}
        </main>
      </div>
    </div>
  );
}
