// SPDX-License-Identifier: LicenseRef-ABPM
import { createContext, useContext, useMemo, type ReactNode } from "react";
import { useLocalizedMany } from "@/shared/fieldTranslations";
import type { Form, FormField } from "./formModel";

/**
 * Tłumaczenia etykiet formularza w innych językach. `scope` to właściciel formularza (np. `process:<id>:inputs`),
 * odnośnik pola: `<scope>:f:<klucz>:label|help|value`, opcji `:o:<klucz opcji>`, kolumny `:c:<klucz>`, sekcji `<scope>:s:<nr>:title`.
 */
export const fieldRef = (scope: string, key: string, part: string) => `${scope}:f:${key}:${part}`;
export const sectionRef = (scope: string, i: number) => `${scope}:s:${i}:title`;

const Scope = createContext<string | null>(null);

/** Edytor formularza: pola dostają ikonę języków, gdy wiadomo, do kogo należy formularz. */
export const FormScopeProvider = ({ scope, children }: { scope?: string; children: ReactNode }) => (scope ? <Scope.Provider value={scope}>{children}</Scope.Provider> : <>{children}</>);
export const useFormScope = () => useContext(Scope);

/** Odnośnik pola w bieżącym formularzu (albo brak, gdy edytor nie zna właściciela). */
export function useFieldRef(key: string, part: string): string | undefined {
  const scope = useFormScope();
  return scope ? fieldRef(scope, key, part) : undefined;
}

function refsOf(form: Form, scope: string): string[] {
  const refs: string[] = [];
  form.sections.forEach((sec, i) => {
    if (sec.title) refs.push(sectionRef(scope, i));
    for (const f of sec.fields) {
      refs.push(fieldRef(scope, f.key, "label"));
      if (f.help) refs.push(fieldRef(scope, f.key, "help"));
      if (f.type === "info" && !f.ai && f.value) refs.push(fieldRef(scope, f.key, "value"));
      for (const o of f.options ?? []) refs.push(fieldRef(scope, f.key, `o:${o.key}`));
      for (const c of f.columns ?? []) refs.push(fieldRef(scope, f.key, `c:${c.key}`));
    }
  });
  return refs;
}

/** Formularz z etykietami w języku użytkownika (bez tłumaczenia zostaje oryginał). Bez `scope` zwraca ten sam obiekt. */
export function useLocalizedForm(form: Form, scope?: string): Form {
  const found = useLocalizedMany(scope ? refsOf(form, scope) : []);
  return useMemo(() => {
    if (!scope || Object.keys(found).length === 0) return form;
    const pick = (ref: string, fallback: string) => found[ref] ?? fallback;
    return {
      ...form,
      sections: form.sections.map((sec, i) => ({
        ...sec,
        title: pick(sectionRef(scope, i), sec.title),
        fields: sec.fields.map(
          (f): FormField => ({
            ...f,
            label: pick(fieldRef(scope, f.key, "label"), f.label),
            help: pick(fieldRef(scope, f.key, "help"), f.help),
            ...(f.type === "info" && !f.ai ? { value: pick(fieldRef(scope, f.key, "value"), f.value ?? "") } : {}),
            options: (f.options ?? []).map((o) => ({ ...o, label: pick(fieldRef(scope, f.key, `o:${o.key}`), o.label) })),
            ...(f.columns ? { columns: f.columns.map((c) => ({ ...c, label: pick(fieldRef(scope, f.key, `c:${c.key}`), c.label) })) } : {}),
          }),
        ),
      })),
    };
  }, [form, scope, found]);
}
