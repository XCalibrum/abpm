// SPDX-License-Identifier: LicenseRef-ABPM
/** Strona publiczna (`/public/page/:token`): bez menu aplikacji, na własnym API gościa. Pokazuje tylko to, co serwer
 *  oddał jako zatwierdzone przez właściciela. */
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { Alert, Card, NoAiAssist, ProgressIndicator } from "@/modules/design_system";
import { useCurrentUser } from "@/modules/shell";
import { CompanyLogo } from "@/modules/shell/CompanyLogo";
import { LocaleSwitcher } from "@/modules/shell/LocaleSwitcher";
import { LoginPage } from "@/modules/shell/LoginPage";
import { api, humanMessage } from "@/shared/api";
import { cn } from "@/shared/cn";
import { useLocale, useT } from "@/shared/i18n";
import { PageApiContext, publicPages, usePageApi } from "./pageApi";
import type { Component, PageNav } from "./pagesApi";
import { PageBody, readParams } from "./PageView";
import { StyledFrame } from "./PageStyle";
import { RecordSections, type RecordField, type RecordSection } from "./RecordSections";

export interface PublicView {
  name: string;
  needs_login: boolean;
  page?: { id: string; name: string; description: string; components: Component[] };
  nav?: PageNav;
  css?: string;
}

/** w ramce na obcej stronie nagłówek i tło zostają tamtej stronie */
const framed = () => {
  try {
    return window.self !== window.top;
  } catch {
    return true;
  }
};

function RecordDetails({ pageId, at, params, back }: { pageId: string; at: string; params: string; back: string }) {
  const t = useT();
  const base = usePageApi().base(pageId);
  const [record, setRecord] = useState<{ object: string; title: string; fields: RecordField[]; sections: RecordSection[] } | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    const [component = "", id = ""] = at.split(":");
    const q = params ? `?params=${encodeURIComponent(params)}` : "";
    api<NonNullable<typeof record>>(`${base}/components/${encodeURIComponent(component)}/records/${encodeURIComponent(id)}${q}`).then(setRecord, (e: unknown) => setError(humanMessage(e)));
  }, [base, at, params]);
  return (
    <div className="space-y-3">
      <Link to={back} className="link inline-block text-sm">
        {t("pages.public.back")}
      </Link>
      {error && <Alert>{error}</Alert>}
      {!record && !error && <ProgressIndicator active step={t("pages.loading")} />}
      {record && (
        <Card title={record.title || record.object} collapseKey="page.public.record">
          <div className="space-y-4">
            <RecordSections fields={record.fields} sections={record.sections} wrap />
          </div>
        </Card>
      )}
    </div>
  );
}

/** Treść strony gościa. `refresh` rośnie, gdy z zewnątrz trzeba odczytać dane od nowa (kiosk). */
export function PublicContent({ view, refresh = 0 }: { view: PublicView & { page: NonNullable<PublicView["page"]> }; refresh?: number }) {
  const t = useT();
  const pages = usePageApi();
  const [search, setSearch] = useSearchParams();
  const raw = search.get("params");
  const params = useMemo(() => readParams(raw), [raw]);
  const setParams = (values: Record<string, string>) =>
    setSearch(
      (p) => {
        const next = { ...readParams(p.get("params")), ...values };
        const used = Object.fromEntries(Object.entries(next).filter(([, v]) => v));
        if (Object.keys(used).length) p.set("params", JSON.stringify(used));
        else p.delete("params");
        return p;
      },
      { replace: true },
    );
  const [version, setVersion] = useState(0);
  const changed = useCallback(() => setVersion((v) => v + 1), []);
  const page = view.page;
  const nav = view.nav ?? { crumbs: [], menu: [], targets: {} };
  const record = search.get("record");
  return (
    <StyledFrame scope={page.id} css={view.css ?? ""}>
      {nav.crumbs.length > 0 && (
        <nav aria-label={t("pages.public.crumbs")} className="flex flex-wrap gap-x-2 text-sm">
          {nav.crumbs.map((c) => (
            <Link key={c.id} to={pages.link(c.id, {})} className="link">
              {c.name}
            </Link>
          ))}
        </nav>
      )}
      <h1 className="xp-title break-words text-xl font-semibold">{page.name}</h1>
      {nav.menu.length > 0 && (
        <nav aria-label={t("pages.menu")} className="xp-menu">
          <ul className="flex flex-wrap gap-1 border-b border-border pb-2">
            {nav.menu.map((m) => (
              <li key={m.id} className="min-w-0">
                <Link to={pages.link(m.id, {})} aria-current={m.current ? "page" : undefined} className={cn("xp-menu-link block break-words rounded-md px-3 py-1.5 text-sm", m.current ? "bg-accent/15 font-semibold text-accent" : "text-muted hover:bg-raised hover:text-text")}>
                  {m.name}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
      )}
      {record ? (
        <RecordDetails key={record} pageId={page.id} at={record} params={raw ?? ""} back={pages.link(page.id, params)} />
      ) : (
        <PageBody key={page.id} components={page.components} pageId={page.id} params={params} setParam={(name, value) => setParams({ [name]: value })} setParams={setParams} targets={nav.targets} version={version + refresh} changed={changed} />
      )}
    </StyledFrame>
  );
}

export function PublicPagePage() {
  const t = useT();
  const locale = useLocale();
  const { token = "", pageId = "" } = useParams();
  const { user } = useCurrentUser();
  const [found, setFound] = useState<{ key: string; view: PublicView } | null>(null);
  const [missing, setMissing] = useState(false);
  const pages = useMemo(() => publicPages(token), [token]);
  const key = `${token}/${pageId}`;
  useEffect(() => {
    setMissing(false);
    const path = pageId ? `${pages.base(pageId)}` : `/public-pages/${token}`;
    api<PublicView>(`${path}?lang=${encodeURIComponent(locale)}`).then(
      (view) => setFound({ key: `${token}/${pageId}`, view }),
      () => setMissing(true),
    );
    // po zalogowaniu strona, która tego wymagała, wczytuje się od nowa
  }, [token, pageId, locale, pages, user?.id]);
  const view = found?.key === key ? found.view : null;
  useEffect(() => {
    if (view?.name) document.title = view.name;
  }, [view?.name]);
  if (view?.needs_login) return <LoginPage />;
  const embedded = framed();
  return (
    <div className={cn("min-h-screen bg-bg", embedded ? "p-2" : "p-3 sm:p-6")}>
      <div className="mx-auto w-full max-w-6xl space-y-4">
        {!embedded && (
          <header className="flex items-center justify-between gap-3">
            <CompanyLogo height={36} />
            <span className="ml-auto">
              <LocaleSwitcher inline />
            </span>
          </header>
        )}
        <main className="space-y-4">
          {missing && <Alert>{t("pages.public.missing")}</Alert>}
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
