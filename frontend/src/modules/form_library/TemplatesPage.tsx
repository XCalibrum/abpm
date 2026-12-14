// SPDX-License-Identifier: LicenseRef-ABPM
import { FileText } from "lucide-react";
import { FolderView, Tile, TileActions, TileIcon } from "@/modules/design_system";
import { api } from "@/shared/api";
import { useT } from "@/shared/i18n";
import type { TemplateSummary } from "./model";

/** „Formularze” w „Pracy”: szablony (formularz z danymi) w folderach, moje i publiczne. */
export function TemplatesPage() {
  const t = useT();
  return (
    <FolderView<TemplateSummary>
      base="/forms"
      scope="forms"
      title={t("nav.forms")}
      emptyIcon={FileText}
      emptyText={t("forms_lib.empty")}
      searchLabel={t("forms_lib.search")}
      newItem={{ to: "/forms/new", label: t("forms_lib.new") }}
      fetchItems={(scope) => api<{ items: TemplateSummary[] }>(`/form-templates?limit=500&scope=${scope}`).then((r) => r.items)}
      idOf={(x) => x.id}
      nameOf={(x) => x.name}
      folderOf={(x) => x.folder_id}
      metaPath={(x) => `/form-templates/${x.id}`}
      renderTile={(x, { dnd, reload, fail }) => (
        <Tile
          to={`/forms/${x.id}`}
          mark={<TileIcon icon={FileText} />}
          title={x.name}
          subtitle={x.description}
          dnd={dnd}
          audit={x}
          meta={[t("forms_lib.filled", { count: x.filled, total: x.field_count })]}
          action={
            x.can_edit ? (
              <TileActions editTo={`/forms/${x.id}`} name={x.name} deletePath={`/form-templates/${x.id}`} deleteTitle={t("forms_lib.delete_title")} deleteMessage={t("forms_lib.delete_confirm", { name: x.name })} onDeleted={reload} onError={fail} sharing={{ visibility: x.visibility, path: `/form-templates/${x.id}`, onChanged: reload }} />
            ) : undefined
          }
        />
      )}
    />
  );
}
