// SPDX-License-Identifier: LicenseRef-ABPM
import { EntitiesFilter, MultiChoiceField, yesNoFilter, type ListFilter, type PickerSource, type TableColumn } from "@/modules/design_system";
import { splitValues } from "@/shared/filterValues";
import { useT } from "@/shared/i18n";
import { TRIGGER_KINDS } from "./processApi";

const AGENTS: PickerSource<{ id: string; name: string; folder_id?: string | null }> = { path: "/agents", folderScope: "agents", toItem: (a) => ({ id: a.id, label: a.name, folder_id: a.folder_id }) };

export function useProcessFilters(): { filters: ListFilter<never>[]; columns: TableColumn[] } {
  const t = useT();
  const trigger = t("list.filter.trigger");
  const filters: ListFilter<never>[] = [
    {
      id: "trigger",
      label: trigger,
      summary: (v) => `${trigger}: ${splitValues(v).map((k) => t(`process.trigger.${k}`)).join(", ")}`,
      assistant: { multi: true, options: [{ value: "", label: t("list.filter.all") }, ...TRIGGER_KINDS.map((k) => ({ value: k as string, label: t(`process.trigger.${k}`) }))] },
      control: (value, onChange) => <MultiChoiceField label={trigger} allLabel={t("list.filter.all")} value={value} onChange={onChange} choices={[...TRIGGER_KINDS.map((k) => ({ value: k, label: t(`process.trigger.${k}`) }))]} />,
    },
    yesNoFilter(t, "human_tasks", t("list.filter.human")),
    yesNoFilter(t, "published", t("list.filter.published")),
    {
      id: "agent",
      label: t("list.filter.agent"),
      summary: () => t("list.filter.agent"),
      control: (value, onChange) => <EntitiesFilter label={t("list.filter.agent")} source={AGENTS} value={value} onChange={onChange} />,
    },
  ];
  return {
    filters,
    columns: [
      { id: "trigger", label: trigger },
      { id: "human_tasks", label: t("list.filter.human") },
      { id: "steps", label: t("list.column.steps") },
      { id: "version", label: t("list.column.version") },
    ],
  };
}
