// SPDX-License-Identifier: LicenseRef-ABPM
import { useMemo } from "react";
import { useLocalizedMany } from "@/shared/fieldTranslations";
import type { ObjectField } from "./ObjectsPage";

/** Odnośniki wartości w innych językach: `object:<id>:name|description`, pole `object:<id>:f:<klucz>:label` (jak w formularzu). */
export const objectScope = (id: string) => `object:${id}`;

/** `useLocalizedMany` zwraca nową mapę przy każdym renderze, a tu wynik trafia do zależności efektów, więc potrzebna stabilna postać. */
function useStable(found: Record<string, string>): Record<string, string> {
  const key = JSON.stringify(found);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  return useMemo(() => found, [key]);
}

/** Etykiety pól obiektu w języku użytkownika (bez tłumaczenia zostaje oryginał). */
export function useLocalizedFields(objectId: string | undefined, fields: ObjectField[]): ObjectField[] {
  const found = useStable(useLocalizedMany(objectId ? fields.map((f) => `${objectScope(objectId)}:f:${f.key}:label`) : []));
  return useMemo(() => {
    if (!objectId || Object.keys(found).length === 0) return fields;
    return fields.map((f) => ({ ...f, label: found[`${objectScope(objectId)}:f:${f.key}:label`] ?? f.label }));
  }, [objectId, fields, found]);
}

const NO_FIELDS: ObjectField[] = [];

/** Obiekt z nazwą, opisem i etykietami pól w języku użytkownika (sekcje zostają, bo ich tytuł jest kluczem układu). */
export function useLocalizedObject<T extends { id: string; name: string; description?: string; fields: ObjectField[] }>(object: T | null | undefined): T | null {
  const id = object?.id;
  const found = useStable(useLocalizedMany(id ? [`${objectScope(id)}:name`, `${objectScope(id)}:description`] : []));
  const fields = useLocalizedFields(id, object?.fields ?? NO_FIELDS);
  return useMemo(() => {
    if (!object) return null;
    return { ...object, name: found[`${objectScope(object.id)}:name`] ?? object.name, description: found[`${objectScope(object.id)}:description`] ?? object.description, fields };
  }, [object, found, fields]);
}
