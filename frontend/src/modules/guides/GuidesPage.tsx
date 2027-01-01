// SPDX-License-Identifier: LicenseRef-ABPM
import { CheckCircle2, Compass, Play, RotateCcw } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { Button, FileImportButton, FolderView, Tile, TileActions, TileIcon } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { LocalizedText } from "@/shared/LocalizedText";
import { useT } from "@/shared/i18n";
import { setActiveGuide, type Guide, type GuideSummary } from "./model";

/** „Przewodnik” w „Pracy”: przewodniki w folderach, moje i publiczne. Rozpoczęcie otwiera kolumnę z krokami. */
export function GuidesPage({ canManage = true }: { canManage?: boolean }) {
  const t = useT();
  const navigate = useNavigate();
  return (
    <FolderView<GuideSummary>
      base="/guides"
      scope="guides"
      title={t("nav.guides")}
      emptyIcon={Compass}
      emptyText={t("guides.empty")}
      searchLabel={t("guides.search")}
      newItem={{ to: "/guides/new", label: t("guides.new") }}
      extraActions={({ fail, reload }) =>
        canManage ? (
          <FileImportButton
            onLoad={(file) =>
              api<{ guide: Guide; unresolved: string[]; listen_skipped?: string[] }>("/guides/import", { method: "POST", body: { file } }).then(
                async (r) => {
                  await reload();
                  const importNotes = [
                    r.unresolved.length > 0 && t("guides.import_unresolved", { steps: r.unresolved.join(", ") }),
                    r.listen_skipped?.length && t("guides.import_listen_skipped", { steps: r.listen_skipped.join(", ") }),
                  ].filter(Boolean);
                  navigate(`/guides/${r.guide.id}`, { state: { importNotes } });
                },
                (e: unknown) => fail(humanMessage(e)),
              )
            }
            onError={(key) => fail(t(key))}
          >
            {t("transfer.import")}
          </FileImportButton>
        ) : null
      }
      fetchItems={(scope) => api<{ items: GuideSummary[] }>(`/guides?limit=500&scope=${scope}`).then((r) => r.items)}
      idOf={(x) => x.id}
      nameOf={(x) => x.name}
      folderOf={(x) => x.folder_id}
      metaPath={(x) => `/guides/${x.id}`}
      renderTile={(x, { dnd, reload, fail }) => {
        const begin = async () => {
          try {
            if (x.status === "done") await api(`/guides/${x.id}/reset`, { method: "POST" });
            await api(`/guides/${x.id}/start`, { method: "POST" });
            setActiveGuide(x.id);
            await reload();
          } catch (e) {
            fail(humanMessage(e));
          }
        };
        const reset = async () => {
          try {
            await api(`/guides/${x.id}/reset`, { method: "POST" });
            await reload();
          } catch (e) {
            fail(humanMessage(e));
          }
        };
        const startLabel = t(x.status === "done" ? "guides.again" : "guides.start");
        const restart = x.status !== "todo" && (
          <Button variant="ghost" className="h-7 w-7 p-0" aria-label={`${t("guides.reset")}: ${x.name}`} title={t("guides.reset")} onClick={() => void reset()}>
            <RotateCcw size={14} aria-hidden />
          </Button>
        );
        return (
          <Tile
            subtitleRef={`guide:${x.id}:description`}
            to={`/guides/${x.id}`}
            mark={<TileIcon icon={x.status === "done" ? CheckCircle2 : Compass} />}
            title={<LocalizedText refKey={`guide:${x.id}:name`} fallback={x.name} />}
            subtitle={x.description}
            dnd={dnd}
            main={{ text: t("process.run"), label: `${startLabel}: ${x.name}`, title: startLabel, icon: Play, disabled: x.step_count === 0, onClick: () => void begin() }}
            meta={[t(`guides.status.${x.status}`), t("guides.steps_done", { done: x.done_count, total: x.step_count })]}
            action={
              x.can_edit && canManage ? (
                <TileActions sharing={{ visibility: x.visibility, path: `/guides/${x.id}`, onChanged: reload }} editTo={`/guides/${x.id}`} name={x.name} deletePath={`/guides/${x.id}`} deleteTitle={t("guides.delete_title")} deleteMessage={t("guides.delete_confirm", { name: x.name })} onDeleted={reload} onError={fail} extra={restart || undefined} />
              ) : (
                restart || undefined
              )
            }
          />
        );
      }}
    />
  );
}
