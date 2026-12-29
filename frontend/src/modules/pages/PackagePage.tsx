// SPDX-License-Identifier: LicenseRef-ABPM
/** Strona gościa w paczce na zewnętrznym serwerze: bez sesji i bez reszty XBPM, linki po `#`. */
import { useEffect, useMemo, useState } from "react";
import { useParams } from "react-router-dom";
import { Alert, NoAiAssist, ProgressIndicator } from "@/modules/design_system";
import { LocaleSwitcher } from "@/modules/shell/LocaleSwitcher";
import { api } from "@/shared/api";
import { useLocale, useT } from "@/shared/i18n";
import { PageApiContext, publicPages } from "./pageApi";
import { PublicContent, type PublicView } from "./PublicPage";

export function PackagePage({ token }: { token: string }) {
  const t = useT();
  const locale = useLocale();
  const { pageId = "" } = useParams();
  const [found, setFound] = useState<{ key: string; view: PublicView } | null>(null);
  const [missing, setMissing] = useState(false);
  const pages = useMemo(() => publicPages(token, ""), [token]);
  useEffect(() => {
    setMissing(false);
    const path = pageId ? pages.base(pageId) : `/public-pages/${token}`;
    api<PublicView>(`${path}?lang=${encodeURIComponent(locale)}`).then(
      (view) => setFound({ key: pageId, view }),
      () => setMissing(true),
    );
  }, [token, pageId, locale, pages]);
  const view = found?.key === pageId ? found.view : null;
  useEffect(() => {
    if (view?.name) document.title = view.name;
  }, [view?.name]);
  return (
    <div className="min-h-screen bg-bg p-3 sm:p-6">
      <div className="mx-auto w-full max-w-6xl space-y-4">
        <div className="flex justify-end">
          <LocaleSwitcher inline />
        </div>
        <main className="space-y-4">
          {(missing || view?.needs_login) && <Alert>{t("pages.package.unavailable")}</Alert>}
          {!view && !missing && <ProgressIndicator active step={t("pages.loading")} />}
          {!missing && view?.page && (
            <PageApiContext.Provider value={pages}>
              <NoAiAssist>
                <PublicContent view={{ ...view, page: view.page }} />
              </NoAiAssist>
            </PageApiContext.Provider>
          )}
        </main>
      </div>
    </div>
  );
}
