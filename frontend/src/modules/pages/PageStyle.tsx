// SPDX-License-Identifier: LicenseRef-ABPM
/** Kontener strony, za który chwytają style (element „Style”). CSS przychodzi z serwera już oczyszczony i zawężony. */
import { useEffect, useState, type ReactNode } from "react";
import { api } from "@/shared/api";

/** Ramka z `contain: paint` należy do aplikacji i style do niej nie sięgają: nic nie wyjdzie poza treść strony. */
export function StyledFrame({ scope, css, children }: { scope: string; css: string; children: ReactNode }) {
  return (
    <div className={css ? "xp-frame" : undefined}>
      {css && <style>{css}</style>}
      <div data-xpage={scope} className="xpage space-y-6">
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
