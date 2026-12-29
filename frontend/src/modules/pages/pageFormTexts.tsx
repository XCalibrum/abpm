// SPDX-License-Identifier: LicenseRef-ABPM
/** Teksty formularza strony w języku użytkownika: własne (strony) przed etykietami pól i opcji obiektu. */
import type { ObjectSection } from "@/modules/objects/layout";
import type { ObjectField } from "@/modules/objects/ObjectsPage";
import { useLocalizedMany } from "@/shared/fieldTranslations";
import { usePageApi } from "./pageApi";

export type PageFormField = ObjectField & { help?: string; own_label?: boolean };

const PAD = "\u200b";

export function useFormTexts(pageId: string, componentId: string, objectId: string | null, fields: PageFormField[], sections: ObjectSection[]) {
  const scope = `page:${pageId}:c:${componentId}`;
  const object = `object:${objectId}`;
  const labelRef = (f: PageFormField) => (f.own_label ? `${scope}:f:${f.key}:label` : `${object}:f:${f.key}:label`);
  const bare = (title: string) => title.split(PAD).join("");
  // gość dostaje teksty już przetłumaczone z serwera i nie ma dostępu do API tłumaczeń
  const isPublic = usePageApi().isPublic;
  const refs = [
    `${scope}:submit`,
    `${scope}:success`,
    ...sections.flatMap((s, i) => (bare(s.title) ? [`${scope}:s:${i}:title`] : [])),
    ...fields.flatMap((f) => [labelRef(f), ...(f.help ? [`${scope}:f:${f.key}:help`] : []), ...f.options.map((o) => `${object}:f:${f.key}:o:${o.key}`)]),
  ];
  const found = useLocalizedMany(isPublic ? [] : refs);
  const seen = new Set<string>();
  const titles = new Map<string, string>();
  const laid = sections.map((s, i) => {
    let title = found[`${scope}:s:${i}:title`] ?? s.title;
    while (seen.has(title)) title += PAD;
    seen.add(title);
    titles.set(s.title, title);
    return { ...s, title };
  });
  return {
    submit: found[`${scope}:submit`],
    success: found[`${scope}:success`],
    sections: laid,
    fields: fields.map((f) => ({
      ...f,
      section: titles.get(f.section ?? "") ?? f.section,
      label: found[labelRef(f)] ?? f.label,
      help: found[`${scope}:f:${f.key}:help`] ?? f.help,
      options: f.options.map((o) => ({ ...o, label: found[`${object}:f:${f.key}:o:${o.key}`] ?? o.label })),
    })),
  };
}
