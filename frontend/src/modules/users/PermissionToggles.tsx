// SPDX-License-Identifier: LicenseRef-ABPM
import { ToggleList } from "@/modules/design_system";
import { useT } from "@/shared/i18n";
import type { PermissionGroup } from "./usersApi";

/** Przełączniki uprawnień w grupach jak w menu (konto i rola). `locked` = wszystko zaznaczone i zablokowane, `disabled` = stan widoczny bez edycji. */
export function PermissionToggles({ groups, value, locked, disabled, onChange }: { groups: PermissionGroup[]; value: string[]; locked?: boolean; disabled?: boolean; onChange: (next: string[]) => void }) {
  const t = useT();
  return (
    <>
      {groups.map((g) => (
        <section key={g.group} aria-label={t(`perm.group.${g.group}`)} className="space-y-1">
          <h3 className="text-xs font-medium text-muted">{t(`perm.group.${g.group}`)}</h3>
          <ToggleList
            label={t(`perm.group.${g.group}`)}
            items={g.permissions.map((p) => {
              // zmiana obejmuje podgląd tego samego zasobu: pole podglądu jest wtedy zaznaczone i zablokowane
              const implied = p.endsWith(".view") && value.includes(`${p.slice(0, -5)}.manage`);
              return { key: p, label: t(`perm.${p}`), checked: !!locked || implied || value.includes(p), disabled: !!locked || !!disabled || implied };
            })}
            onToggle={(p, on) => onChange(on ? [...value, p] : value.filter((x) => x !== p))}
          />
        </section>
      ))}
    </>
  );
}
