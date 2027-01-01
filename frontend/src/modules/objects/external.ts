// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useState } from "react";
import { api } from "@/shared/api";
import type { ObjectField, ObjectFieldType } from "./ObjectsPage";

/** Źródło obiektu zewnętrznego: tabela albo zapytanie w usłudze z łącznikiem. Rekordy zostają w tamtym systemie. */
export interface External {
  service_id: string;
  /** puste = aktywne środowisko usługi */
  environment: string;
  source: "table" | "query";
  resource: string;
  query: string;
  /** kolumny, które razem wskazują jeden wiersz */
  key: string[];
  allow_create: boolean;
  allow_update: boolean;
  allow_delete: boolean;
  /** pole daty zmiany rekordu: zakłada usługę wyzwalającą „Rekord zewnętrzny” (puste = bez niej) */
  changed_field?: string;
}
export type WriteRight = "allow_create" | "allow_update" | "allow_delete";

export interface SourceColumn {
  name: string;
  type: string;
  nullable: boolean;
}
export type SuggestedField = Pick<ObjectField, "key" | "label" | "type" | "date_format"> & { column: string };
export interface SourcePreview {
  columns: SourceColumn[];
  /** proponowany klucz (puste dla zapytania) */
  key: string[];
  fields: SuggestedField[];
}

/** Typy pól, które system źródłowy udźwignie. */
export const EXTERNAL_TYPES: ObjectFieldType[] = ["text", "textarea", "number", "date", "boolean", "choice", "reference"];
export const MAX_KEY = 5;

export const emptySource = (service_id: string): External => ({ service_id, environment: "", source: "table", resource: "", query: "", key: [], allow_create: false, allow_update: false, allow_delete: false });

/** Zwykły obiekt pozwala na wszystko, zewnętrzny tylko na to, co włączono. */
export const allows = (object: { external?: External | null } | null | undefined, right: WriteRight): boolean => !object?.external || object.external[right];

export const previewSource = (external: External) => api<SourcePreview>("/objects/external/preview", { method: "POST", body: { external } });

/** Kolumny zapisanego źródła (do wyboru kolumny pola). Brak dostępu do systemu = pusta lista. */
export function useSourceColumns(external: External | null | undefined): SourceColumn[] {
  const [columns, setColumns] = useState<SourceColumn[]>([]);
  const key = external ? JSON.stringify([external.service_id, external.environment, external.source, external.resource, external.query]) : "";
  useEffect(() => {
    if (!external) return setColumns([]);
    let alive = true;
    previewSource(external).then(
      (r) => alive && setColumns(r.columns),
      () => alive && setColumns([]),
    );
    return () => void (alive = false);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `key` to treść źródła, prawa zapisu nie zmieniają kolumn
  }, [key]);
  return columns;
}
