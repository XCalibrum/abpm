// SPDX-License-Identifier: LicenseRef-ABPM
/** Podgląd strony dla gości w usłudze „Strona”: elementy tylko do odczytu jeden pod drugim, bez kart, a po prawej
 *  klamra z oczkiem, które element chowa, z tym, co gość zobaczy, i z tym, co może zrobić. Dane idą z tras podglądu, przyciętych jak dla gościa. */
import { Eye, EyeOff } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Alert, Button, NoAiAssist, ProgressIndicator, Switch } from "@/modules/design_system";
import { api, apiUrl, humanMessage } from "@/shared/api";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import { PageApiContext, type PageApi } from "./pageApi";
import type { Component } from "./pagesApi";
import { Body } from "./PageView";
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
  look?: string;
}

const nothing = () => undefined;

/** Klamra „}” na całą wysokość elementu: cztery ćwiartki łuków, więc wygląda tak samo przy każdej wysokości. */
function Brace({ strong }: { strong: boolean }) {
  const color = strong ? "border-accent/60" : "border-border";
  const piece = cn("w-[9px] flex-1", color);
  return (
    <span aria-hidden className="flex w-4 shrink-0 flex-col">
      <span className={cn(piece, "self-start rounded-tr-lg border-r-2 border-t-2")} />
      <span className={cn(piece, "self-end rounded-bl-lg border-b-2 border-l-2")} />
      <span className={cn(piece, "self-end rounded-tl-lg border-l-2 border-t-2")} />
      <span className={cn(piece, "self-start rounded-br-lg border-b-2 border-r-2")} />
    </span>
  );
}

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

  const body = (c: Component) => <Body c={c} pageId={page.id} params={{}} setParam={nothing} setParams={nothing} targets={{}} version={0} changed={nothing} />;

  const element = (c: Component) => {
    // nagłówek sekcji to sam tytuł, bez danych, więc nie ma czego chować
    if (c.type === "section") return c.title && !c.hide_title ? <h3 key={c.id} className="border-b border-border pb-1 text-base font-semibold">{c.title}</h3> : null;
    const meta = page.components.find((m) => m.id === c.id);
    const title = c.title && <p className="break-words text-sm font-semibold">{c.title}</p>;
    if (!meta)
      return (
        <div key={c.id} {...({ inert: "" } as object)} className="pointer-events-none">
          {body(c)}
        </div>
      );
    const key = `${page.id}/${c.id}`;
    const shown = !!choice.shown[key];
    const name = label(meta);
    return (
      <div key={c.id} className="flex items-stretch gap-2">
        {/* sama treść nie reaguje na klikanie ani klawiaturę */}
        <div {...({ inert: "" } as object)} data-id={c.id} className={cn("xp-block pointer-events-none min-w-0 flex-1 space-y-1.5 py-1", !shown && "opacity-30 grayscale")}>
          {title}
          {body(c)}
        </div>
        <Brace strong={shown} />
        <div className="w-36 shrink-0 space-y-1.5 self-center text-xs sm:w-56">
          <Button variant="ghost" aria-pressed={shown} aria-label={`${t("pages.public.show")}: ${name}`} title={`${t("pages.public.show")}: ${name}`} onClick={() => setChoice((x) => ({ ...x, shown: { ...x.shown, [key]: !shown } }))}>
            {shown ? <Eye size={16} aria-hidden /> : <EyeOff size={16} aria-hidden />}
          </Button>
          {!shown && <p className="font-medium text-muted">{t("pages.public.hidden")}</p>}
          {meta.changed && <p className="text-warning">{t("pages.public.changed")}</p>}
          {meta.static && published && !meta.on && !meta.hidden && <p className="text-warning">{t("pages.public.static_new")}</p>}
          {shown && meta.sees.length > 0 && <p className="break-words text-muted">{t("pages.public.sees", { fields: meta.sees.join(", ") })}</p>}
          {shown && meta.dropped.length > 0 && <p className="break-words text-muted">{t("pages.public.dropped", { fields: meta.dropped.join(", ") })}</p>}
          {shown && meta.actions.map((a) => <Switch key={a} checked={(choice.actions[key] ?? []).includes(a)} onChange={(on) => toggleAction(key, a, on)} label={t(`pages.public.can_${a}`)} ariaLabel={`${t(`pages.public.can_${a}`)}: ${name}`} />)}
          {shown && meta.type === "form" && !(choice.actions[key] ?? []).length && <p className="text-warning">{t("pages.public.form_needs_action")}</p>}
        </div>
      </div>
    );
  };

  if (error) return <Alert>{error}</Alert>;
  if (!view) return <ProgressIndicator active step={t("pages.loading")} />;
  return (
    <div className="space-y-2">
      <div role="group" aria-label={`${t("pages.public.preview")}: ${page.name}`} className="min-w-0">
        <PageApiContext.Provider value={pages}>
          <NoAiAssist>
            <StyledFrame scope={view.page.id} css={view.css ?? ""} look={view.look} flush={false}>
              <div className="space-y-3">{view.page.components.filter((c) => c.type !== "style").map(element)}</div>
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
