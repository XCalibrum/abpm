// SPDX-License-Identifier: LicenseRef-ABPM
import { EntitiesFilter, entityResolver, MultiChoiceField, yesNoFilter, type ListFilter, type PagedItems, type PickerSource, type TableColumn } from "@/modules/design_system";
import { splitValues } from "@/shared/filterValues";
import { useT } from "@/shared/i18n";
import { EFFORTS, isAlias, type AgentSummary, type Effort, type LibrarySkill } from "./agentsApi";

/** brak własnego ustawienia (domyślny z Ustawień), tak jak w API */
const DEFAULT = "@default";

export type AgentPage = PagedItems<AgentSummary> & { models: string[] };

const SKILLS: PickerSource<LibrarySkill> = { path: "/skills", folderScope: "skills", toItem: (k) => ({ id: k.id, label: k.name, folder_id: k.folder_id }) };

export function modelLabel(t: ReturnType<typeof useT>, model: string | null | undefined): string {
  if (!model || model === DEFAULT) return t("list.filter.default");
  return isAlias(model) ? t(`model.${model}`) : model;
}

export const effortLabel = (t: ReturnType<typeof useT>, effort: Effort | string | null | undefined): string => (!effort || effort === DEFAULT ? t("list.filter.default") : t(`agent.effort.${effort}`));

export function useAgentFilters(): { filters: ListFilter<never>[]; columns: TableColumn[] } {
  const t = useT();
  const all = { value: "", label: t("list.filter.all") };
  const filters: ListFilter<AgentPage>[] = [
    {
      id: "model",
      label: t("list.filter.model"),
      summary: (v) => `${t("list.filter.model")}: ${splitValues(v).map((m) => modelLabel(t, m)).join(", ")}`,
      assistant: { multi: true, hint: `${DEFAULT} = ${t("list.filter.default")}` },
      control: (value, onChange, meta) => {
        // model z zapisanego widoku, którego nikt już nie używa, też musi być widoczny
        const models = [...new Set([...(meta?.models ?? []), ...splitValues(value)])];
        return <MultiChoiceField label={t("list.filter.model")} allLabel={t("list.filter.all")} value={value} onChange={onChange} choices={models.map((m) => ({ value: m, label: modelLabel(t, m) }))} />;
      },
    },
    {
      id: "effort",
      label: t("list.filter.effort"),
      summary: (v) => `${t("list.filter.effort")}: ${splitValues(v).map((e) => effortLabel(t, e)).join(", ")}`,
      assistant: { multi: true, options: [all, ...[DEFAULT, ...EFFORTS].map((e) => ({ value: e as string, label: effortLabel(t, e) }))] },
      control: (value, onChange) => <MultiChoiceField label={t("list.filter.effort")} allLabel={t("list.filter.all")} value={value} onChange={onChange} choices={[DEFAULT, ...EFFORTS].map((e) => ({ value: e, label: effortLabel(t, e) }))} />,
    },
    {
      id: "skill",
      label: t("list.filter.skill"),
      summary: () => t("list.filter.skill"),
      assistant: { multi: true, resolve: entityResolver(SKILLS, (name) => t("view.param.no_match", { name })) },
      control: (value, onChange) => <EntitiesFilter label={t("list.filter.skill")} source={SKILLS} value={value} onChange={onChange} />,
    },
  ];
  return {
    filters: [...(filters as ListFilter<never>[]), yesNoFilter(t, "sub_agents", t("list.filter.sub_agents"))],
    columns: [
      { id: "model", label: t("list.filter.model") },
      { id: "effort", label: t("list.filter.effort") },
      { id: "skills", label: t("list.column.skills") },
      { id: "sub_agents", label: t("list.filter.sub_agents") },
    ],
  };
}
