// SPDX-License-Identifier: LicenseRef-ABPM
/** Reguły walidacji obiektu: wczytanie i zapis (działają od razu, mają wersję osobną od pól). */
import { useCallback, useEffect, useState } from "react";
import { pruneFilter, type FilterGroup } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import type { ObjectField } from "./ObjectsPage";

export interface ValidationRule {
  key: string;
  name: string;
  /** warunek błędu: formuła albo `when` */
  formula: string;
  when?: FilterGroup | null;
  message: string;
  field: string;
  active: boolean;
  /** dlaczego reguła nie działa (np. usunięte pole), dopisuje serwer */
  problem?: string;
}

export interface RuleOwner {
  name: string;
  fields: ObjectField[];
  rules?: ValidationRule[];
  rules_revision?: string;
}

export function useRuleOwner(objectId: string) {
  const [object, setObject] = useState<RuleOwner | null>(null);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(() => {
    api<RuleOwner>(`/objects/${objectId}`).then(setObject, (e: unknown) => setError(humanMessage(e)));
  }, [objectId]);
  useEffect(load, [load]);
  return { object, setObject, error, setError, load };
}

export const saveRules = (objectId: string, rules: ValidationRule[], query = "") =>
  api<RuleOwner>(`/objects/${objectId}/rules${query}`, { method: "PUT", body: { rules: rules.map((r) => ({ key: r.key, name: r.name, formula: r.formula, when: r.formula ? null : r.when && pruneFilter(r.when), message: r.message, field: r.field, active: r.active })) } });

export const checkFormula = (objectId: string, formula: string) => api<{ error: string }>(`/objects/${objectId}/rules/check`, { method: "POST", body: { formula } });
