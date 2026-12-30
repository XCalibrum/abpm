// SPDX-License-Identifier: LicenseRef-ABPM
/** Podgląd strony dla gości w usłudze „Strona”: strona tylko do odczytu, a przy każdym elemencie oczko, które go
 *  chowa, to, co gość zobaczy, i to, co może zrobić. Dane idą z tras podglądu, przyciętych jak dla gościa. */
import { Eye, EyeOff } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Alert, Button, NoAiAssist, ProgressIndicator, Switch } from "@/modules/design_system";
import { api, apiUrl, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { PageApiContext, type PageApi } from "./pageApi";
import type { Component } from "./pagesApi";
import { Body, PageBody } from "./PageView";
import { StyledFrame } from "./PageStyle";
import type { Choice, PublicComponent, PublicPageState } from "./PublicLink";

/** Adresy komponentów w podglądzie. Linki donikąd nie prowadzą, bo podgląd jest tylko do oglądania. */
function previewPages(root: string): PageApi {
  return {
    isPublic: true,
    base: (pageId) => `${root}/pages/${pageId}`,
    image: (pageId, imageId) => apiUrl(`${root}/pages/${pageId}/images/${encodeURIComponent(imageId)}`),
    link: () => "#",
    record: () => "#",
  };
}

interface View {
  page: { id: string; components: Component[] };
  css?: string;
}

const nothing = () => undefined;

export function PagePreview({ serviceId, rootId, page, choice, setChoice, published }: { serviceId: string; rootId: string; page: PublicPageState; choice: Choice; setChoice: (next: (c: Choice) => Choice) => void; /** link był już zapisany, więc nowe treści czekają na zgodę */ published: boolean }) {
  const t = useT();
  const root = `/trigger-services/${serviceId}/preview/${rootId}`;
  const pages = useMemo(() => previewPages(root), [root]);
  const [view, setView] = useState<View | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api<View>(page.id === rootId ? root : `${root}/pages/${page.id}`).then(setView, (e: unknown) => setError(humanMessage(e)));
  }, [root, rootId, page.id]);

  const label = (c: PublicComponent) => c.title || t(`pages.type.${c.type}`);
  const toggleAction = (key: string, action: string, on: boolean) => setChoice((c) => ({ ...c, actions: { ...c.actions, [key]: on ? [...(c.actions[key] ?? []), action] : (c.actions[key] ?? []).filter((a) => a !== action) } }));
  const blocked = page.components.filter((c) => c.blocked);

  const element = (c: Component) => {
    const meta = page.components.find((m) => m.id === c.id);
    if (!meta) return undefined; // klocki bez danych i treści (np. odstępy) nie mają czego chować
    const key = `${page.id}/${c.id}`;
    const shown = !!choice.shown[key];
    const name = label(meta);
    return (
      <div className="space-y-1.5">
        <div className="flex items-start gap-2">
          <div className="min-w-0 flex-1 space-y-0.5 text-xs">
            {!shown && <p className="font-medium text-muted">{t("pages.public.hidden")}</p>}
            {meta.changed && <p className="text-warning">{t("pages.public.changed")}</p>}
            {meta.static && published && !meta.on && !meta.hidden && <p className="text-warning">{t("pages.public.static_new")}</p>}
            {shown && meta.sees.length > 0 && <p className="break-words text-muted">{t("pages.public.sees", { fields: meta.sees.join(", ") })}</p>}
            {shown && meta.dropped.length > 0 && <p className="break-words text-muted">{t("pages.public.dropped", { fields: meta.dropped.join(", ") })}</p>}
          </div>
          <Button variant="ghost" aria-pressed={shown} aria-label={`${t("pages.public.show")}: ${name}`} title={`${t("pages.public.show")}: ${name}`} onClick={() => setChoice((x) => ({ ...x, shown: { ...x.shown, [key]: !shown } }))}>
            {shown ? <Eye size={16} aria-hidden /> : <EyeOff size={16} aria-hidden />}
          </Button>
        </div>
        {shown && meta.actions.map((a) => <Switch key={a} checked={(choice.actions[key] ?? []).includes(a)} onChange={(on) => toggleAction(key, a, on)} label={t(`pages.public.can_${a}`)} ariaLabel={`${t(`pages.public.can_${a}`)}: ${name}`} />)}
        {shown && meta.type === "form" && !(choice.actions[key] ?? []).length && <p className="text-xs text-warning">{t("pages.public.form_needs_action")}</p>}
        {/* sama treść nie reaguje na klikanie ani klawiaturę */}
        <div {...({ inert: "" } as object)} className={shown ? "pointer-events-none" : "pointer-events-none opacity-30 grayscale"}>
          <Body c={c} pageId={page.id} params={{}} setParam={nothing} setParams={nothing} targets={{}} version={0} changed={nothing} />
        </div>
      </div>
    );
  };

  if (error) return <Alert>{error}</Alert>;
  if (!view) return <ProgressIndicator active step={t("pages.loading")} />;
  return (
    <div className="space-y-2">
      <div role="group" aria-label={`${t("pages.public.preview")}: ${page.name}`} className="min-w-0 rounded-lg border border-dashed border-border p-2">
        <PageApiContext.Provider value={pages}>
          <NoAiAssist>
            <StyledFrame scope={view.page.id} css={view.css ?? ""} flush={false}>
              <PageBody components={view.page.components} site={false} pageId={page.id} params={{}} setParam={nothing} setParams={nothing} targets={{}} version={0} changed={nothing} sample={element} />
            </StyledFrame>
          </NoAiAssist>
        </PageApiContext.Provider>
      </div>
      {blocked.map((c) => (
        <p key={c.id} className="break-words text-sm text-muted">
          {label(c)}: {t("pages.public.hidden")} {c.blocked}
        </p>
      ))}
    </div>
  );
}
