// SPDX-License-Identifier: LicenseRef-ABPM
import { textField, useAssistantForm } from "@/shared/assistantForm";
import { AlertTriangle, CheckCircle2, Copy, Play, Stethoscope, User, Workflow } from "lucide-react";
import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { useAccess } from "@/modules/shell";
import { AgentAvatar } from "@/modules/agents/AgentAvatar";
import { Button, FolderView, FormPage, InputField, RichTextField, ShareButton, Tile, TileActions, TileIcon, useElementIcon, type PagedItems, type TileDnd } from "@/modules/design_system";
import { api, ApiError, humanMessage, type ApiIssue } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { useLocalized } from "@/shared/fieldTranslations";
import { useDoctorReady } from "./DoctorPage";
import type { PoolOut, ProcessDetail, ProcessSummary } from "./processApi";
import { useProcessFilters } from "./processFilters";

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

function ProcessTile({ p, readOnly, onDuplicate, duplicating, onDeleted, onError, dnd, doctor }: { doctor: boolean; p: ProcessSummary; readOnly: boolean; onDuplicate: (id: string) => void; duplicating: boolean; onDeleted: () => void | Promise<void>; onError: (message: string) => void; dnd: TileDnd }) {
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
  const shownName = useLocalized(`process:${p.id}:name`, p.name);
  const shownDescription = useLocalized(`process:${p.id}:description`, p.description);
  const subtitle = shownDescription || p.pools.map((x) => x.name).join(" · ");
  const navigate = useNavigate();
  const label = `${t("agent.duplicate")}: ${p.name}`;
  const runLabel = `${t("process.run")}: ${p.name}`;
  return (
    <Tile
      dnd={dnd}
      audit={p}
      to={readOnly && p.trigger_kind !== "event" ? `/runs/new?process=${p.id}` : `/processes/${p.id}`}
      mark={<PoolStack processId={p.id} pools={p.pools} />}
      markTop
      title={shownName}
      subtitle={subtitle}
      meta={meta}
      version={p}
      cells={{
        trigger: p.trigger_kind ? t(`process.trigger.${p.trigger_kind}`) : "",
        human_tasks: t(p.human_tasks ? "list.filter.yes" : "list.filter.no"),
        steps: p.step_count,
        version: p.published_version === null ? t("list.filter.no") : `v${p.published_version}`,
      }}
      action={
        <TileActions
          editTo={`/processes/${p.id}`}
          readOnly={readOnly}
          name={p.name}
          deletePath={`/processes/${p.id}`}
          deleteTitle={t("process.delete_title")}
          deleteMessage={t("process.delete_confirm", { name: p.name })}
          onDeleted={onDeleted}
          onError={onError}
          extra={
            <>
              {doctor && (
                <Button variant="ghost" className="h-7 w-7 p-0 text-accent motion-safe:animate-[octo-pulse_2s_ease-in-out_infinite]" aria-label={`${t("doctor.title")}: ${p.name}`} title={t("doctor.hint")} onClick={() => navigate(`/processes/${p.id}/doctor`)}>
                  <Stethoscope size={14} aria-hidden />
                </Button>
              )}
              {!readOnly && <ShareButton kind="process" id={p.id} name={p.name} visibility={p.visibility} onChanged={onDeleted} />}
              {p.trigger_kind !== "event" && (
                <Button variant="ghost" className="h-7 w-7 p-0" aria-label={runLabel} title={p.ready ? runLabel : t("process.run_blocked")} disabled={!p.ready || p.published_version === null} onClick={() => navigate(`/runs/new?process=${p.id}`)}>
                  <Play size={14} aria-hidden />
                </Button>
              )}
              {!readOnly && (
                <Button variant="ghost" className="h-7 w-7 p-0" aria-label={label} title={label} disabled={duplicating} onClick={() => void onDuplicate(p.id)}>
                  <Copy size={14} aria-hidden />
                </Button>
              )}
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
  const readOnly = !useAccess().allows("process.manage");
  const doctorReady = useDoctorReady(!readOnly);
  const { filters, columns } = useProcessFilters();
  return (
    <FolderView<ProcessSummary>
      readOnly={readOnly}
      base="/processes"
      scope="processes"
      transfer="process"
      title={t("nav.processes")}
      emptyIcon={Workflow}
      emptyText={t("empty.processes")}
      searchLabel={t("process.search")}
      newItem={{ to: "/processes/new", label: t("process.new") }}
      fetchPage={(query) => api<PagedItems<ProcessSummary>>(`/processes?${query}`)}
      filters={filters}
      columns={columns}
      idOf={(p) => p.id}
      nameOf={(p) => p.name}
      folderOf={(p) => p.folder_id}
      metaPath={(p) => `/processes/${p.id}`}
      renderTile={(p, { dnd, reload, fail }) => (
        <ProcessTile
          p={p}
          doctor={doctorReady.has(p.id)}
          readOnly={readOnly}
          dnd={dnd}
          duplicating={duplicating.has(p.id)}
          onDeleted={reload}
          onError={fail}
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

  useAssistantForm({ fields: [textField("name", t("process.name"), name, setName, { required: true }), textField("description", t("process.description"), description, setDescription)] });
  return (
    <FormPage title={t("process.new")} crumbs={[{ label: t("nav.processes"), to: "/processes" }]} cancelTo="/processes" onSubmit={create} submitLabel={t("agent.create")} busy={busy} errors={errors}>
      <InputField label={t("process.name")} value={name} onChange={setName} required error={issues.find((i) => i.path === "name")?.message} />
      <RichTextField label={t("process.description")} value={description} onChange={setDescription} minRows={6} />
    </FormPage>
  );
}
