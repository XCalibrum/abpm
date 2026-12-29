// SPDX-License-Identifier: LicenseRef-ABPM
import { ChoiceField, EntityFilter, entityResolver, yesNoFilter, type ListFilter, type PagedItems, type PickerSource, type TableColumn } from "@/modules/design_system";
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
      summary: (v) => `${t("list.filter.model")}: ${modelLabel(t, v)}`,
      assistant: { hint: `${DEFAULT} = ${t("list.filter.default")}` },
      control: (value, onChange, meta) => {
        // model z zapisanego widoku, którego nikt już nie używa, też musi być widoczny
        const models = [...new Set([...(meta?.models ?? []), ...(value ? [value] : [])])];
        return <ChoiceField modal label={t("list.filter.model")} buttonLabel={t("list.filter.all")} value={value} onChange={onChange} choices={[all, ...models.map((m) => ({ value: m, label: modelLabel(t, m) }))]} />;
      },
    },
    {
      id: "effort",
      label: t("list.filter.effort"),
      summary: (v) => `${t("list.filter.effort")}: ${effortLabel(t, v)}`,
      assistant: { options: [all, ...[DEFAULT, ...EFFORTS].map((e) => ({ value: e as string, label: effortLabel(t, e) }))] },
      control: (value, onChange) => <ChoiceField modal label={t("list.filter.effort")} buttonLabel={t("list.filter.all")} value={value} onChange={onChange} choices={[all, ...[DEFAULT, ...EFFORTS].map((e) => ({ value: e, label: effortLabel(t, e) }))]} />,
    },
    {
      id: "skill",
      label: t("list.filter.skill"),
      summary: () => t("list.filter.skill"),
      assistant: { resolve: entityResolver(SKILLS, (name) => t("view.param.no_match", { name })) },
      control: (value, onChange) => <EntityFilter label={t("list.filter.skill")} source={SKILLS} value={value} onChange={onChange} />,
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
