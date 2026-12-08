// SPDX-License-Identifier: LicenseRef-ABPM
import { AlertTriangle, CheckCircle2, Copy, Globe, Lock, Play, User, Workflow } from "lucide-react";
import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { AgentAvatar } from "@/modules/agents/AgentAvatar";
import { Button, FolderView, FormPage, InputField, Tile, TileActions, TileIcon, useElementIcon, type TileDnd } from "@/modules/design_system";
import { api, ApiError, humanMessage, type ApiIssue } from "@/shared/api";
import { useT } from "@/shared/i18n";
import type { PoolOut, ProcessDetail, ProcessSummary } from "./processApi";

/** Znak kafelka: własna ikona procesu, awatary agentów z torów (najwyżej trzy) albo ikona procesu. */
function PoolStack({ processId, pools }: { processId: string; pools: PoolOut[] }) {
  const shown = pools.slice(0, 3);
  const own = { kind: "process", id: processId };
  const custom = useElementIcon(own);
  if (custom || !shown.length) return <TileIcon icon={Workflow} of={own} />;
  return (
    <span aria-hidden className="relative h-[3.75rem] w-[3.75rem] shrink-0">
      {shown.map((p, i) => {
        const style = { left: i * 10, top: i * 10, zIndex: 3 - i };
        return p.avatar ? (
          <span key={p.id} className="absolute rounded-lg ring-2 ring-surface" style={style}>
            <AgentAvatar id={p.agent_id ?? undefined} name={p.agent_name ?? p.name} color={p.avatar.color} size={shown.length > 1 ? 39 : 60} />
          </span>
        ) : (
          <span key={p.id} className="absolute grid place-items-center rounded-lg bg-raised text-muted ring-2 ring-surface" style={{ ...style, width: shown.length > 1 ? 39 : 60, height: shown.length > 1 ? 39 : 60 }}>
            <User size={21} />
          </span>
        );
      })}
    </span>
  );
}

function ProcessTile({ p, onDuplicate, duplicating, onVisibility, onDeleted, onError, dnd }: { p: ProcessSummary; onDuplicate: (id: string) => void; duplicating: boolean; onVisibility: (p: ProcessSummary) => void; onDeleted: () => void | Promise<void>; onError: (message: string) => void; dnd: TileDnd }) {
  const t = useT();
  const meta = [<>{t("process.step_count", { count: p.step_count })}</>];
  meta.push(
    p.ready ? (
      <>
        <CheckCircle2 size={12} className="text-success" aria-hidden />
        {t("process.ready")}
      </>
    ) : (
      <>
        <AlertTriangle size={12} className="text-warning" aria-hidden />
        {t("process.issue_count", { count: p.issue_count })}
      </>
    ),
  );
  if (p.published_version === null) meta.push(<>{t("process.tile.unpublished")}</>);
  else meta.push(<>{`v${p.published_version}${p.has_unpublished_changes ? ` · ${t("process.tile.draft")}` : ""}`}</>);
  const subtitle = p.description || p.pools.map((x) => x.name).join(" · ");
  const navigate = useNavigate();
  const label = `${t("agent.duplicate")}: ${p.name}`;
  const runLabel = `${t("process.run")}: ${p.name}`;
  return (
    <Tile
      actionCount={3}
      dnd={dnd}
      audit={p}
      to={`/processes/${p.id}`}
      mark={<PoolStack processId={p.id} pools={p.pools} />}
      markTop
      title={p.name}
      subtitle={subtitle}
      meta={meta}
      action={
        <TileActions
          editTo={`/processes/${p.id}`}
          name={p.name}
          deletePath={`/processes/${p.id}`}
          deleteTitle={t("process.delete_title")}
          deleteMessage={t("process.delete_confirm", { name: p.name })}
          onDeleted={onDeleted}
          onError={onError}
          extra={
            <>
              <Button variant="ghost" className="h-7 w-7 p-0" aria-label={`${t(p.visibility === "public" ? "visibility.make_private" : "visibility.make_public")}: ${p.name}`} title={t(p.visibility === "public" ? "visibility.public" : "visibility.private")} onClick={() => void onVisibility(p)}>
                {p.visibility === "public" ? <Globe size={14} aria-hidden /> : <Lock size={14} aria-hidden />}
              </Button>
              <Button variant="ghost" className="h-7 w-7 p-0" aria-label={runLabel} title={p.ready ? runLabel : t("process.run_blocked")} disabled={!p.ready || p.published_version === null} onClick={() => navigate(`/runs/new?process=${p.id}`)}>
                <Play size={14} aria-hidden />
              </Button>
              <Button variant="ghost" className="h-7 w-7 p-0" aria-label={label} title={label} disabled={duplicating} onClick={() => void onDuplicate(p.id)}>
                <Copy size={14} aria-hidden />
              </Button>
            </>
          }
        />
      }
    />
  );
}

export function ProcessesPage() {
  const t = useT();
  const [duplicating, setDuplicating] = useState<Set<string>>(new Set());
  return (
    <FolderView<ProcessSummary>
      base="/processes"
      scope="processes"
      transfer="process"
      title={t("nav.processes")}
      emptyIcon={Workflow}
      emptyText={t("empty.processes")}
      searchLabel={t("process.search")}
      newItem={{ to: "/processes/new", label: t("process.new") }}
      fetchItems={(scope) => api<{ items: ProcessSummary[] }>(`/processes${scope === "all" ? "" : `?scope=${scope}`}`).then((r) => r.items)}
      idOf={(p) => p.id}
      nameOf={(p) => p.name}
      folderOf={(p) => p.folder_id}
      metaPath={(p) => `/processes/${p.id}`}
      renderTile={(p, { dnd, reload, fail }) => (
        <ProcessTile
          p={p}
          dnd={dnd}
          duplicating={duplicating.has(p.id)}
          onDeleted={reload}
          onError={fail}
          onVisibility={async (x) => {
            try {
              await api(`/processes/${x.id}/meta`, { method: "PATCH", body: { visibility: x.visibility === "public" ? "private" : "public" } });
              await reload();
            } catch (e) {
              fail(humanMessage(e));
            }
          }}
          onDuplicate={async (id) => {
            setDuplicating((cur) => new Set(cur).add(id));
            try {
              await api<ProcessDetail>(`/processes/${id}/duplicate`, { method: "POST" });
              await reload();
            } catch (e) {
              fail(humanMessage(e));
            } finally {
              setDuplicating((cur) => {
                const next = new Set(cur);
                next.delete(id);
                return next;
              });
            }
          }}
        />
      )}
    />
  );
}

/** Nowy proces (podwidok `/processes/new`): nazwa i opis, resztę buduje się w edytorze. */
export function ProcessCreatePage() {
  const t = useT();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [issues, setIssues] = useState<ApiIssue[]>([]);
  const [errors, setErrors] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);

  const create = async () => {
    setBusy(true);
    try {
      const p = await api<ProcessDetail>("/processes", { method: "POST", body: { name, description } });
      const folder = params.get("folder");
      if (folder) await api(`/processes/${p.id}/meta`, { method: "PATCH", body: { folder_id: folder } });
      navigate(`/processes/${p.id}`, { replace: true });
    } catch (e) {
      setIssues(e instanceof ApiError ? e.issues : []);
      setErrors(e instanceof ApiError && e.issues.length ? [] : [humanMessage(e)]);
    } finally {
      setBusy(false);
    }
  };

  return (
    <FormPage title={t("process.new")} crumbs={[{ label: t("nav.processes"), to: "/processes" }]} cancelTo="/processes" onSubmit={create} submitLabel={t("agent.create")} busy={busy} errors={errors}>
      <div className="grid gap-4 sm:grid-cols-2">
        <InputField label={t("process.name")} value={name} onChange={setName} required error={issues.find((i) => i.path === "name")?.message} />
        <InputField label={t("process.description")} value={description} onChange={setDescription} />
      </div>
    </FormPage>
  );
}
