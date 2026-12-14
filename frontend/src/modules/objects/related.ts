// SPDX-License-Identifier: LicenseRef-ABPM
/** Listy powiązane na widoku rekordu: typy z API. */
import type { ObjectField } from "./ObjectsPage";

export interface RelatedColumn {
  field: string;
  link: boolean;
}

export interface RelatedListDef {
  id: string;
  name: string;
  child_object_id: string;
  child_name: string;
  /** pole „Odwołanie” obiektu podrzędnego */
  field: string;
  columns: RelatedColumn[];
  run_action: boolean;
  /** pola opublikowanej wersji obiektu podrzędnego */
  fields: ObjectField[];
  /** obiekt podrzędny nie ma już pola łączącego */
  broken: boolean;
}
