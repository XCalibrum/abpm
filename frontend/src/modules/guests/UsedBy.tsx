// SPDX-License-Identifier: LicenseRef-ABPM
import { RelatedList } from "@/modules/design_system";
import { api } from "@/shared/api";
import { useT } from "@/shared/i18n";
import type { Access, UsedBy } from "./guestsApi";

/** Gdzie wskazano gościa albo grupę, z samym odpięciem. */
export function UsedByList({ items, id, field, onChanged, onError }: { items: UsedBy[]; id: string; field: "people" | "groups"; onChanged: () => void; onError: (e: unknown) => void }) {
  const t = useT();
  const detach = async (item: UsedBy) => {
    try {
      const base = `/guests/${item.kind}/${item.subject_id}`;
      const { access } = await api<{ access: Access }>(`${base}?limit=1`);
      await api(`${base}/access`, { method: "PUT", body: { people: access.people, groups: access.groups, prefill: access.prefill, [field]: access[field].filter((x) => x !== id) } });
      onChanged();
    } catch (e) {
      onError(e);
    }
  };
  return (
    <RelatedList
      label={t("guests.used_by")}
      collapseKey="guests.used_by"
      items={items.map((item) => ({
        id: `${item.kind}:${item.subject_id}`,
        name: item.name,
        to: item.kind === "trigger" ? `/config/triggers/${item.subject_id}/guests` : undefined,
        onRemove: () => void detach(item),
        removeLabel: t("guests.detach_from", { name: item.name }),
      }))}
    />
  );
}
