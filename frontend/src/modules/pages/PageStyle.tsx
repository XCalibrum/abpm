// SPDX-License-Identifier: LicenseRef-ABPM
/** Kontener strony, za który chwytają style (element „Style”). CSS przychodzi z serwera już oczyszczony i zawężony,
 *  a `look` to styl graficzny strony (`data-xlook`, reguły w `looks.css`). */
import { useEffect, useState, type ReactNode } from "react";
import { api } from "@/shared/api";
import { cn } from "@/shared/cn";
import { hasPagePhoto, pagePhoto, photoUrl, useLook } from "@/shared/look";
import { PageLookContext, toPageLook, type PageLook } from "@/shared/pageLooks";
import { useTheme } from "@/shared/theme";
import "./looks.css";

/** Ramka z `contain: paint` należy do aplikacji i style do niej nie sięgają: nic nie wyjdzie poza treść strony. */
export function StyledFrame({ scope, css, look, children, flush = false }: { scope: string; css: string; look?: string; children: ReactNode; /** strona WWW: bez marginesów, sekcje od krawędzi do krawędzi */ flush?: boolean }) {
  const shown = toPageLook(look);
  const photo = pagePhoto.use();
  const theme = useLook();
  const { resolved } = useTheme();
  // „Zwykły” nie ma własnego motywu graficznego, więc bierze tło wybranego motywu (dzień albo noc)
  const banner = shown === "plain" ? photoUrl(resolved === "dark" ? "night" : "day", theme) : photoUrl(shown, "pages");
  return (
    <div className={css ? cn("xp-frame", flush && "xp-frame-flush") : undefined}>
      {css && <style>{css}</style>}
      <div data-xpage={scope} data-xlook={shown} data-xpage-flush={flush ? "" : undefined} className={flush ? "xpage" : "xpage space-y-6"}>
        {photo && hasPagePhoto(shown, theme) && <img src={banner} alt="" data-testid="page-photo" className={cn("h-44 w-full object-cover object-[75%_80%]", !flush && "rounded-xl")} />}
        <PageLookContext.Provider value={shown}>{children}</PageLookContext.Provider>
      </div>
    </div>
  );
}

/** Style opublikowanej strony i jej styl graficzny. Błąd = strona bez dodatkowych stylów. */
export function usePageStyle(pageId: string): { css: string; look: PageLook } {
  const [found, setFound] = useState<{ id: string; css: string; look: PageLook } | null>(null);
  useEffect(() => {
    let live = true;
    api<{ css?: string; look?: string }>(`/pages/${pageId}/style`).then(
      (r) => live && setFound({ id: pageId, css: typeof r?.css === "string" ? r.css : "", look: toPageLook(r?.look) }),
      () => live && setFound(null),
    );
    return () => {
      live = false;
    };
  }, [pageId]);
  return found?.id === pageId ? found : { css: "", look: "plain" };
}

/** Styl graficzny w edytorze: własny z elementu „Style” po wyłączeniu systemowego, inaczej z Ustawień. */
export const previewLook = (style: { system_off?: boolean; look?: string } | undefined, system: PageLook): PageLook => (style?.system_off ? toPageLook(style.look) : system);

/** Style szkicu dla podglądu w edytorze (zawężone do kontenera „preview”) i systemowy styl graficzny. */
export function usePreviewStyle(css: string): { css: string; systemLook: PageLook } {
  const [found, setFound] = useState<{ css: string; systemLook: PageLook }>({ css: "", systemLook: "plain" });
  useEffect(() => {
    let live = true;
    api<{ css?: string; system_look?: string }>("/pages/style/preview", { method: "POST", body: { css } }).then(
      (r) => live && setFound({ css: typeof r?.css === "string" ? r.css : "", systemLook: toPageLook(r?.system_look) }),
      () => live && setFound({ css: "", systemLook: "plain" }),
    );
    return () => {
      live = false;
    };
  }, [css]);
  return found;
}
