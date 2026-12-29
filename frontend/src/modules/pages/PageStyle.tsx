// SPDX-License-Identifier: LicenseRef-ABPM
/** Kontener strony, za który chwytają style (element „Style”). CSS przychodzi z serwera już oczyszczony i zawężony. */
import { useEffect, useState, type ReactNode } from "react";
import { api } from "@/shared/api";
import { cn } from "@/shared/cn";

/** Ramka z `contain: paint` należy do aplikacji i style do niej nie sięgają: nic nie wyjdzie poza treść strony. */
export function StyledFrame({ scope, css, children, flush = false }: { scope: string; css: string; children: ReactNode; /** strona WWW: bez marginesów, sekcje od krawędzi do krawędzi */ flush?: boolean }) {
  return (
    <div className={css ? cn("xp-frame", flush && "xp-frame-flush") : undefined}>
      {css && <style>{css}</style>}
      <div data-xpage={scope} className={flush ? "xpage" : "xpage space-y-6"}>
        {children}
      </div>
    </div>
  );
}

/** Style opublikowanej strony razem z dziedziczonymi po stronach nadrzędnych. Błąd = strona bez dodatkowych stylów. */
export function usePageCss(pageId: string): string {
  const [found, setFound] = useState<{ id: string; css: string } | null>(null);
  useEffect(() => {
    let live = true;
    api<{ css?: string }>(`/pages/${pageId}/style`).then(
      (r) => live && setFound({ id: pageId, css: typeof r?.css === "string" ? r.css : "" }),
      () => live && setFound(null),
    );
    return () => {
      live = false;
    };
  }, [pageId]);
  return found?.id === pageId ? found.css : "";
}

/** Style szkicu dla podglądu w edytorze (zawężone do kontenera „preview”). */
export function usePreviewCss(css: string, inherit: boolean, parentId: string, pageId?: string): string {
  const [found, setFound] = useState("");
  useEffect(() => {
    let live = true;
    api<{ css?: string }>("/pages/style/preview", { method: "POST", body: { css, inherit, parent_id: parentId || null, page_id: pageId ?? "" } }).then(
      (r) => live && setFound(typeof r?.css === "string" ? r.css : ""),
      () => live && setFound(""),
    );
    return () => {
      live = false;
    };
  }, [css, inherit, parentId, pageId]);
  return found;
}
