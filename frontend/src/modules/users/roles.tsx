// SPDX-License-Identifier: LicenseRef-ABPM
import { useCallback, useEffect, useMemo, useState } from "react";
import type { PickerSource } from "@/modules/design_system";
import { api } from "@/shared/api";
import { useT } from "@/shared/i18n";

export interface RoleOption {
  id: string;
  /** pusta = wbudowana bez własnej nazwy, tłumaczona po kluczu */
  name: string;
  builtin: boolean;
}

/** Nazwa roli do pokazania: własna, a dla wbudowanej bez własnej nazwy z tłumaczeń. */
export function useRoleName() {
  const t = useT();
  return useCallback((key: string, name?: string) => name || t(`role.${key}`), [t]);
}

/** Źródło wyboru ról dla `PickerField` i `PickerChoiceField` (szukanie i strony po stronie serwera). */
export function useRoleSource(path = "/role-options"): PickerSource<RoleOption> {
  const roleName = useRoleName();
  return useMemo(() => ({ path, toItem: (r: RoleOption) => ({ id: r.id, label: roleName(r.id, r.name) }) }), [path, roleName]);
}

/** Nazwy wszystkich ról do list i podsumowań: `label(klucz)`. */
export function useRoleLabels(): (key: string) => string {
  const roleName = useRoleName();
  const [names, setNames] = useState<Record<string, string>>({});
  useEffect(() => {
    api<{ items: RoleOption[] }>("/role-options").then(
      (r) => setNames(Object.fromEntries((r.items ?? []).map((x) => [x.id, x.name]))),
      () => setNames({}),
    );
  }, []);
  return useCallback((key: string) => roleName(key, names[key]), [roleName, names]);
}
