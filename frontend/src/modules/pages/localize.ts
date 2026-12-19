// SPDX-License-Identifier: LicenseRef-ABPM
import { useMemo } from "react";
import { useLocalizedMany } from "@/shared/fieldTranslations";
import type { PageDetail } from "./pagesApi";

/** Odnośniki: `page:<id>:name|description`, tytuł elementu `page:<id>:c:<id elementu>:title`. */
export const componentTitleRef = (pageId: string, componentId: string) => `page:${pageId}:c:${componentId}:title`;

/** Strona z nazwą, opisem i tytułami elementów w języku użytkownika (bez tłumaczenia zostaje oryginał). */
export function useLocalizedPage(page: PageDetail | null): PageDetail | null {
  const refs = page ? [`page:${page.id}:name`, `page:${page.id}:description`, ...page.components.filter((c) => c.title).map((c) => componentTitleRef(page.id, c.id))] : [];
  const found = useLocalizedMany(refs);
  const key = JSON.stringify(found);
  return useMemo(() => {
    if (!page || key === "{}") return page;
    return {
      ...page,
      name: found[`page:${page.id}:name`] ?? page.name,
      description: found[`page:${page.id}:description`] ?? page.description,
      components: page.components.map((c) => ({ ...c, title: found[componentTitleRef(page.id, c.id)] ?? c.title })),
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [page, key]);
}
