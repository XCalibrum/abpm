// SPDX-License-Identifier: LicenseRef-ABPM
/** Układy rekordu obiektu: wczytanie i zapis (osobno od pól, bo to wygląd bez wersji). */
import { useCallback, useEffect, useState } from "react";
import { api, humanMessage } from "@/shared/api";
import { useElementLive } from "@/shared/live";
import type { RecordLayout } from "./layout";
import type { ObjectField } from "./ObjectsPage";

export interface LayoutOwner {
  name: string;
  fields: ObjectField[];
  layouts?: RecordLayout[];
  /** wersja samych układów: pola mają własną, więc zapis układów nie koliduje z edycją pól */
  layouts_revision?: string;
}

export function useLayoutOwner(objectId: string) {
  const [object, setObject] = useState<LayoutOwner | null>(null);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(() => {
    api<LayoutOwner>(`/objects/${objectId}`).then(setObject, (e: unknown) => setError(humanMessage(e)));
  }, [objectId]);
  useEffect(load, [load]);
  return { object, setObject, error, setError, load };
}

export const saveLayouts = (objectId: string, layouts: RecordLayout[], query = "") => api<LayoutOwner>(`/objects/${objectId}/layouts${query}`, { method: "PUT", body: { layouts } });

/** Lista układów na karcie odświeża się, gdy obiekt zmieni ktoś inny. */
export function useLiveLayouts(objectId: string, load: () => void) {
  useElementLive("object", objectId, load);
}

/** Pola, na których można postawić warunek układu (pliki i wartości poufne odpadają). */
export const conditionFields = (fields: ObjectField[]) => fields.filter((f) => f.type !== "file" && !f.confidential);
