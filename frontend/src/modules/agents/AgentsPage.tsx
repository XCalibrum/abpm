// SPDX-License-Identifier: LicenseRef-ABPM
import { BookOpen, Bot, Copy, Cpu, GitBranchPlus, GitFork, Globe, Loader2, Lock, MessageSquare, Network, Sparkles, Wrench } from "lucide-react";
import { useEffect, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { Button, FolderView, FormPage, InputField, LinkButton, Tile, TileActions, type TileDnd } from "@/modules/design_system";
import { api, ApiError, humanMessage, type ApiIssue } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { namesPreview } from "@/shared/namesPreview";
import { useLiveSelector } from "@/shared/live";
import { AgentAvatar } from "./AgentAvatar";
import { COLORS, isAlias, type AgentDetail, type AgentSummary } from "./agentsApi";

function AgentTile({ agent, onDuplicate, duplicating, onVisibility, onDeleted, onError, dnd }: { agent: AgentSummary; onDuplicate: (id: string) => void; duplicating: boolean; onVisibility: (a: AgentSummary) => void; onDeleted: () => void | Promise<void>; onError: (message: string) => void; dnd: TileDnd }) {
  const t = useT();
  // znacznik „pracuje” ze strumienia na żywo (agent ma trwające uruchomienie)
  const working = useLiveSelector((s) => Object.values(s.runs).some((r) => r.agent_id === agent.id && r.status === "running"));
  const meta = [
    <>
      <Cpu size={12} aria-hidden />
      {agent.model ? (isAlias(agent.model) ? t(`model.${agent.model}`) : agent.model) : t("agent.model.default_short")}
    </>,
  ];
  if (working)
    meta.unshift(
      <span className="inline-flex items-center gap-1 font-medium text-accent">
        <Loader2 size={12} aria-hidden className="motion-safe:animate-spin" />
        {t("agent.working")}
      </span>,
    );
  if (agent.parent_id)
    meta.unshift(
      <span title={t("agent.child.badge")} aria-label={t("agent.child.badge")} className="inline-flex items-center">
        <GitFork size={12} aria-hidden />
      </span>,
    );
  if (agent.skill_count)
    meta.push(
      <>
        <Sparkles size={12} aria-hidden />
        {t("agent.skill_count", { count: agent.skill_count })}
      </>,
    );
  if (agent.tool_count)
    meta.push(
      <>
        <Wrench size={12} aria-hidden />
        {t("agent.tool_count", { count: agent.tool_count })}
      </>,
    );
  if (agent.knowledge_count)
    meta.push(
      <>
        <BookOpen size={12} aria-hidden />
        {t("agent.knowledge_count", { count: agent.knowledge_count })}
      </>,
    );
  if (agent.children_count > 0)
    meta.push(
      <>
        <GitBranchPlus size={12} aria-hidden />
        {t("agent.tree.children", { direct: agent.children_count, total: agent.descendants_count })}
      </>,
    );
  if (agent.used_by_agents?.length) {
    const all = agent.used_by_agents.map((u) => u.name);
    const names = namesPreview(t, all, 3);
    meta.push(
      <span title={t("agent.sub_agent_of_title", { names: all.join(", ") })} aria-label={t("agent.sub_agent_of_title", { names })}>
        <Network size={12} className="mr-1 inline" aria-hidden />
        {t("agent.sub_agent_of", { names })}
      </span>,
    );
  }
  const chatLabel = `${t("agent.chat")}: ${agent.name}`;
  const duplicateLabel = `${t("agent.duplicate")}: ${agent.name}`;
  const visibilityLabel = `${t(agent.visibility === "public" ? "visibility.make_private" : "visibility.make_public")}: ${agent.name}`;
  return (
    <Tile
      to={`/agents/${agent.id}`}
      mark={<AgentAvatar id={agent.id} name={agent.name} color={agent.avatar.color} imageSize={72} />}
      title={agent.name}
      subtitle={agent.role}
      meta={meta}
      dnd={dnd}
      audit={agent}
      action={
        <TileActions
          editTo={`/agents/${agent.id}`}
          name={agent.name}
          deletePath={`/agents/${agent.id}`}
          deleteTitle={t("agent.delete_title")}
          deleteMessage={t("agent.delete_confirm", { name: agent.name })}
          onDeleted={onDeleted}
          onError={onError}
          extra={
            <>
              <LinkButton to={`/agents/${agent.id}/chat`} variant="ghost" className="h-7 w-7 p-0" aria-label={chatLabel} title={chatLabel}>
                <MessageSquare size={14} aria-hidden />
              </LinkButton>
              <Button variant="ghost" className="h-7 w-7 p-0" aria-label={visibilityLabel} title={t(agent.visibility === "public" ? "visibility.public" : "visibility.private")} onClick={() => void onVisibility(agent)}>
                {agent.visibility === "public" ? <Globe size={14} aria-hidden /> : <Lock size={14} aria-hidden />}
              </Button>
              <Button variant="ghost" className="h-7 w-7 p-0" aria-label={duplicateLabel} title={duplicateLabel} disabled={duplicating} onClick={() => void onDuplicate(agent.id)}>
                <Copy size={14} aria-hidden />
              </Button>
            </>
          }
        />
      }
    />
  );
}

/** Agenci jak katalogi i pliki (`FolderView`): kafelki agentów i folderów, breadcrumb, przeciąganie. */
export function AgentsPage() {
  const t = useT();
  const [duplicating, setDuplicating] = useState<Set<string>>(new Set());
  return (
    <FolderView<AgentSummary>
      base="/agents"
      scope="agents"
      transfer="agent"
      title={t("nav.agents")}
      emptyIcon={Bot}
      emptyText={t("empty.agents")}
      searchLabel={t("agent.tree.search")}
      newItem={{ to: "/agents/new", label: t("agent.new") }}
      fetchItems={(scope) => api<{ items: AgentSummary[] }>(`/agents${scope === "all" ? "" : `?scope=${scope}`}`).then((r) => r.items)}
      idOf={(a) => a.id}
      nameOf={(a) => a.name}
      folderOf={(a) => a.folder_id}
      metaPath={(a) => `/agents/${a.id}`}
      renderTile={(agent, { dnd, reload, fail }) => (
        <AgentTile
          agent={agent}
          dnd={dnd}
          duplicating={duplicating.has(agent.id)}
          onDeleted={reload}
          onError={fail}
          onVisibility={async (a) => {
            try {
              await api(`/agents/${a.id}/meta`, { method: "PATCH", body: { visibility: a.visibility === "public" ? "private" : "public" } });
              await reload();
            } catch (e) {
              fail(humanMessage(e));
            }
          }}
          onDuplicate={async (id) => {
            setDuplicating((cur) => new Set(cur).add(id));
            try {
              await api<AgentDetail>(`/agents/${id}/duplicate`, { method: "POST" });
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

/** Nowy child agent (podwidok `/agents/:agentId/child/new`): nazwa i opcjonalnie pola, które od razu nadpisuje. */
export function AgentChildCreatePage() {
  const t = useT();
  const navigate = useNavigate();
  const { agentId = "" } = useParams();
  const [parent, setParent] = useState<AgentDetail | null>(null);
  const [name, setName] = useState("");
  const [errors, setErrors] = useState<string[]>([]);
  const [issues, setIssues] = useState<ApiIssue[]>([]);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api<AgentDetail>(`/agents/${agentId}`).then(setParent, (e: unknown) => setErrors([humanMessage(e)]));
  }, [agentId]);

  const create = async () => {
    if (!parent) return;
    setBusy(true);
    try {
      // child dziedziczy wszystko; to, co zmienisz na jego stronie, staje się nadpisaniem
      const child = await api<AgentDetail>(`/agents/${agentId}/children`, { method: "POST", body: { name, overrides: {} } });
      navigate(`/agents/${child.id}`, { replace: true });
    } catch (e) {
      setIssues(e instanceof ApiError ? e.issues : []);
      setErrors(e instanceof ApiError && e.issues.length ? [] : [humanMessage(e)]);
    } finally {
      setBusy(false);
    }
  };

  return (
    <FormPage title={t("agent.child.create")} crumbs={[{ label: t("nav.agents"), to: "/agents" }, ...(parent ? [{ label: parent.name, to: `/agents/${parent.id}` }] : [])]} cancelTo="/agents" onSubmit={create} submitLabel={t("agent.create")} busy={busy} errors={errors}>
      <InputField label={t("agent.name")} value={name} onChange={setName} required error={issues.find((i) => i.path === "name")?.message} />
      <p className="text-sm text-muted">{t("agent.child.hint")}</p>
    </FormPage>
  );
}

/** Nowy agent (podwidok `/agents/new`): nazwa i rola, resztę ustawia się na stronie agenta. */
export function AgentCreatePage() {
  const t = useT();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [name, setName] = useState("");
  const [role, setRole] = useState("");
  const [issues, setIssues] = useState<ApiIssue[]>([]);
  const [errors, setErrors] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);

  const create = async () => {
    setBusy(true);
    try {
      // losowy kolor na start — można go zmienić na stronie agenta
      const avatar = { color: COLORS[Math.floor(Math.random() * COLORS.length)], variant: 0 };
      // nowy agent dostaje domyślnego wykonawcę z Ustawień (model: domyślny tego wykonawcy)
      const runtime = await api<{ items: { key: string; value: unknown }[] }>("/settings").then(
        (r) => r.items.find((i) => i.key === "agents.default_runtime")?.value,
        () => undefined,
      );
      const agent = await api<AgentDetail>("/agents", { method: "POST", body: { name, role, avatar, ...(typeof runtime === "string" ? { runtime } : {}) } });
      const folder = params.get("folder");
      if (folder) await api(`/agents/${agent.id}/meta`, { method: "PATCH", body: { folder_id: folder } });
      navigate(`/agents/${agent.id}`, { replace: true });
    } catch (e) {
      setIssues(e instanceof ApiError ? e.issues : []);
      setErrors(e instanceof ApiError && e.issues.length ? [] : [humanMessage(e)]);
    } finally {
      setBusy(false);
    }
  };

  return (
    <FormPage title={t("agent.new")} crumbs={[{ label: t("nav.agents"), to: "/agents" }]} cancelTo="/agents" onSubmit={create} submitLabel={t("agent.create")} busy={busy} errors={errors}>
      <div className="grid gap-4 sm:grid-cols-2">
        <InputField label={t("agent.name")} value={name} onChange={setName} required error={issues.find((i) => i.path === "name")?.message} />
        <InputField label={t("agent.role")} value={role} onChange={setRole} placeholder={t("agent.role_placeholder")} />
      </div>
    </FormPage>
  );
}
