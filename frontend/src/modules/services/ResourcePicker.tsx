// SPDX-License-Identifier: LicenseRef-ABPM
import { ChoiceList, PickerDialog } from "@/modules/design_system";
import { api } from "@/shared/api";
import { useT } from "@/shared/i18n";

export interface Resource {
  name: string;
  kind: string;
  description: string;
}

export interface ResourceColumns {
  resource: string;
  columns: { name: string; type: string; nullable: boolean }[];
  key: string[];
}

const KINDS = ["table", "view", "collection", "index", "alias", "stream", "hash"];
const at = (environment?: string | null) => (environment ? `environment=${encodeURIComponent(environment)}` : "");

export const describeResource = (serviceId: string, name: string, environment?: string | null): Promise<ResourceColumns> =>
  api<ResourceColumns>(`/services/${serviceId}/resources/describe?name=${encodeURIComponent(name)}&${at(environment)}`);

/** Okno wyboru tabeli (kolekcji, indeksu) systemu: szukanie i strony liczy sam system. */
export function ResourceDialog({ open, onOpenChange, serviceId, environment, value, title, onPick }: { open: boolean; onOpenChange: (open: boolean) => void; serviceId: string; environment?: string | null; value: string | null; /** tytuł okna, gdy źródłem nie jest tabela */ title?: string; onPick: (name: string) => void }) {
  const t = useT();
  const label = title ?? t("svc.query.pick_table");
  return (
    <PickerDialog<Resource>
      open={open}
      onOpenChange={onOpenChange}
      title={label}
      source={{ path: `/services/${serviceId}/resources${environment ? `?${at(environment)}` : ""}`, toItem: (r) => ({ id: r.name, label: r.name }) }}
      render={(rows) => (
        <ChoiceList
          label={label}
          value={value}
          choices={rows.map((r) => (r.kind === "interface" ? { value: r.name, label: r.description, detail: r.name } : { value: r.name, label: r.name, detail: [KINDS.includes(r.kind) ? t(`svc.query.kind.${r.kind}`) : r.kind, r.description].filter(Boolean).join(" · ") }))}
          onChange={onPick}
        />
      )}
    />
  );
}
