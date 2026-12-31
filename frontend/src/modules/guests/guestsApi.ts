// SPDX-License-Identifier: LicenseRef-ABPM
import type { AuditInfo, PickerSource } from "@/modules/design_system";

export const BASE = "/config/guests";
export const CATALOG = "/guest-catalog";

export interface Person extends AuditInfo {
  id: string;
  email: string;
  name: string;
  language: string;
  active: boolean;
}

export interface Group extends AuditInfo {
  id: string;
  name: string;
  description: string;
  kind: "list" | "records";
  /** liczba osób, dla grupy z rekordów `null` */
  count: number | null;
}

export interface UsedBy {
  kind: string;
  subject_id: string;
  name: string;
  /** widok, w którym zarządza się gośćmi tego elementu */
  to: string;
}

export interface Access {
  people: string[];
  groups: string[];
  prefill: Record<string, string>;
  /** obiekty wskazanych grup z rekordów */
  objects: string[];
}

export const personSource = (path: string, link: boolean): PickerSource<Person> => ({
  path,
  toItem: (p) => ({ id: p.id, label: p.name || p.email, detail: p.name ? p.email : undefined, to: link ? `${BASE}/people/${p.id}` : undefined }),
});

export const groupSource = (path: string, link: boolean, detail: (g: Group) => string): PickerSource<Group> => ({
  path,
  toItem: (g) => ({ id: g.id, label: g.name, detail: detail(g), to: link ? `${BASE}/groups/${g.id}` : undefined }),
});
