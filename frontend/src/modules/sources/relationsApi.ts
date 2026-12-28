// SPDX-License-Identifier: LicenseRef-ABPM
/** Powiązania wiedzy z tym, co z niej powstało (moduł backendu `sources`). */

export const RELATION_KINDS = ["issue", "merge_request", "script", "file", "answer", "link", "other"] as const;
/** elementy XBPM: wartością jest identyfikator, a nazwę zna tylko osoba z dostępem */
export const ELEMENT_KINDS = ["process_run", "conversation", "library_file", "record"] as const;
export type ElementKind = (typeof ELEMENT_KINDS)[number];
export type RelationKind = (typeof RELATION_KINDS)[number] | ElementKind;
export const isElement = (kind: RelationKind): kind is ElementKind => (ELEMENT_KINDS as readonly string[]).includes(kind);

export interface Relation {
  id: string;
  knowledge_id: string;
  knowledge_title: string;
  /** dokument, do którego przypięto powiązanie (null = całe źródło albo dokument zniknął) */
  document_id: string | null;
  document_title: string | null;
  document_missing: boolean;
  kind: RelationKind;
  value: string;
  title: string;
  note: string;
  origin: "human" | "agent" | "system";
  author: string;
  agent: string;
  /** nazwa osoby, która jako jedyna (z właścicielem) widzi wpis */
  limited_to: string | null;
  created_at: string;
  updated_at: string;
  /** czemu pasuje do szukanego: dokładnie, po słowach albo podobnym znaczeniem */
  match?: "exact" | "text" | "similar" | "";
  can_change: boolean;
  can_release: boolean;
  /** cudzy wpis agenta w tle albo element bez dostępu: bez treści, można go tylko usunąć */
  hidden?: boolean;
  /** element XBPM, na który wskazuje powiązanie */
  element?: { title: string; url: string } | null;
}

export const relationPath = (knowledgeId: string, relationId: string) => `/knowledge/${knowledgeId}/relations/${relationId}`;
export const relationRoute = (knowledgeId: string, relationId: string) => `/config/knowledge/${knowledgeId}/relations/${relationId}`;
export const RELATIONS_SEARCH = "/config/knowledge/relations";
