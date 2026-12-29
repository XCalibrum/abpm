// SPDX-License-Identifier: LicenseRef-ABPM
import { useMemo } from "react";
import { useLocalizedMany } from "@/shared/fieldTranslations";
import type { Component, PageDetail } from "./pagesApi";

/** Odnośniki: `page:<id>:name|description`, tytuł elementu `page:<id>:c:<id elementu>:title`. */
export const componentTitleRef = (pageId: string, componentId: string) => `page:${pageId}:c:${componentId}:title`;

const TEXTS = ["eyebrow", "accent", "note", "text"] as const;
const ITEM_TEXTS = ["title", "text", "badge", "value", "unit", "link_label", "group"] as const;
export const textRef = (pageId: string, componentId: string, key: string) => `page:${pageId}:c:${componentId}:${key}`;
export const itemRef = (pageId: string, componentId: string, itemId: string, key: string) => textRef(pageId, componentId, `i:${itemId}:${key}`);

/** Odnośniki wszystkich wpisanych tekstów elementu (puste nie mają czego tłumaczyć). */
function textRefs(pageId: string, c: Component): string[] {
  return [
    ...(c.title ? [componentTitleRef(pageId, c.id)] : []),
    ...TEXTS.filter((k) => c[k]).map((k) => textRef(pageId, c.id, k)),
    ...(c.points ?? []).map((_, n) => textRef(pageId, c.id, `p:${n}`)),
    ...(c.items ?? []).flatMap((i) => [...ITEM_TEXTS.filter((k) => i[k]).map((k) => itemRef(pageId, c.id, i.id, k)), ...(i.points ?? []).map((_, n) => itemRef(pageId, c.id, i.id, `p:${n}`))]),
  ];
}

function localized(pageId: string, c: Component, found: Record<string, string>): Component {
  const out: Component = { ...c, title: found[componentTitleRef(pageId, c.id)] ?? c.title };
  for (const k of TEXTS) {
    const value = found[textRef(pageId, c.id, k)];
    if (value) out[k] = value;
  }
  if (c.points) out.points = c.points.map((p, n) => found[textRef(pageId, c.id, `p:${n}`)] ?? p);
  if (c.items)
    out.items = c.items.map((i) => {
      const item = { ...i };
      for (const k of ITEM_TEXTS) item[k] = found[itemRef(pageId, c.id, i.id, k)] ?? item[k];
      item.points = (i.points ?? []).map((p, n) => found[itemRef(pageId, c.id, i.id, `p:${n}`)] ?? p);
      return item;
    });
  return out;
}

/** Strona z nazwą, opisem i tytułami elementów w języku użytkownika (bez tłumaczenia zostaje oryginał). */
export function useLocalizedPage(page: PageDetail | null): PageDetail | null {
  const refs = page ? [`page:${page.id}:name`, `page:${page.id}:description`, ...page.components.flatMap((c) => textRefs(page.id, c))] : [];
  const found = useLocalizedMany(refs);
  const key = JSON.stringify(found);
  return useMemo(() => {
    if (!page || key === "{}") return page;
    return {
      ...page,
      name: found[`page:${page.id}:name`] ?? page.name,
      description: found[`page:${page.id}:description`] ?? page.description,
      components: page.components.map((c) => localized(page.id, c, found)),
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [page, key]);
}
