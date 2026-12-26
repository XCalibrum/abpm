// SPDX-License-Identifier: LicenseRef-ABPM
/** Układy rekordu obiektu: wczytanie i zapis (osobno od pól, bo to wygląd bez wersji). */
import { useCallback, useEffect, useState } from "react";
import { api, humanMessage } from "@/shared/api";
import type { RecordLayout } from "./layout";
import type { ObjectField } from "./ObjectsPage";

export interface LayoutOwner {
  name: string;
  fields: ObjectField[];
  layouts?: RecordLayout[];
}

export function useLayoutOwner(objectId: string) {
  const [object, setObject] = useState<LayoutOwner | null>(null);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(() => {
    api<LayoutOwner>(`/objects/${objectId}`).then(setObject, (e: unknown) => setError(humanMessage(e)));
  }, [objectId]);
  useEffect(load, [load]);
  return { object, error, setError, load };
}

export const saveLayouts = (objectId: string, layouts: RecordLayout[]) => api(`/objects/${objectId}/layouts`, { method: "PUT", body: { layouts } });

/** Pola, na których można postawić warunek układu (pliki i wartości poufne odpadają). */
export const conditionFields = (fields: ObjectField[]) => fields.filter((f) => f.type !== "file" && !f.confidential);
