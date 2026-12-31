// SPDX-License-Identifier: LicenseRef-ABPM
import { textField, useAssistantForm } from "@/shared/assistantForm";
import type { AuditInfo } from "@/modules/design_system";
import { BookOpen, Bot, Boxes, Files, FileText, Waypoints, FolderOpen, GitBranch, Globe, Hammer, Network, ScrollText, Server, Sparkles, Terminal, Trash2, Type, Wrench, type LucideIcon, SquareTerminal } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { Button, Card, ConfirmDialog, ExportLink, FolderView, FormPage, InputField, LinkButton, RelatedList, RichTextField, Segmented, Switch, TextArea, Tile, TileActions, TileIcon, PickerField, ToggleList, type PickerSource, IconField } from "@/modules/design_system";
import type { CatalogTool } from "@/modules/services/McpPage";
import { PresenceMark, SyncNotice, useTouched, useVersioned } from "@/modules/presence";
import { api, ApiError, humanMessage, type ApiIssue, type Page as ApiPage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { CredentialPicker } from "@/modules/services/CredentialPicker";
import { AddressAccessFields, DEFAULT_CONFIG, FileLimitsFields, INDEXED_KINDS, IndexSettingsFields, RELATIONS_SEARCH, RelationsCard, SourceIndexPanel, useSourceKind, type KnowledgeConfig } from "@/modules/sources";
import type { Credential } from "@/modules/services/credentialKinds";
import { useCurrentUser } from "@/modules/shell/CurrentUser";
import { EmptyLibrary, McpServersPicker } from "./AgentPage";
import { SkillAbpmDataCard } from "./SkillAbpmDataCard";
import { ServiceToolsPicker } from "./ServiceToolsPicker";
import { BUILDER_SCOPES, BUILTIN_GROUPS, COMMAND_PREFIX, isGuideMode, refOf, sameRef, type BuilderScope, type BuiltinEntry, type KnowledgeInput, type KnowledgeKind, type LibraryKnowledge, type LibrarySkill, type SkillInput } from "./agentsApi";
import { LocalizedText } from "@/shared/LocalizedText";

const SKILLS = "/config/skills";
const KNOWLEDGE = "/config/knowledge";
const KIND_ICONS: Record<KnowledgeKind, LucideIcon> = { dir: FolderOpen, url: Globe, repo: GitBranch, text: Type, files: Files };
const KINDS: KnowledgeKind[] = ["dir", "url", "repo", "text", "files"];

function usedBy(t: ReturnType<typeof useT>, names: string[]) {
  return (
    <>
      <Bot size={12} aria-hidden />
      {t("library.used_by", { count: names.length })}
    </>
  );
}

export function SkillsPage() {
  const t = useT();
  return (
    <FolderView<LibrarySkill>
      base={SKILLS}
      scope="skills"
      transfer="skill"
      title={t("nav.skills")}
      emptyIcon={Sparkles}
      emptyText={t("empty.skills")}
      searchLabel={t("skill.search")}
      newItem={{ to: `${SKILLS}/new`, label: t("skill.new") }}
      fetchItems={(scope) => api<{ items: LibrarySkill[] }>(`/skills${scope === "all" ? "" : `?scope=${scope}`}`).then((r) => r.items)}
      idOf={(k) => k.id}
      nameOf={(k) => k.name}
      folderOf={(k) => k.folder_id}
      metaPath={(k) => `/skills/${k.id}`}
      renderTile={(k, { dnd, reload, fail }) => (
        <Tile
          to={`${SKILLS}/${k.id}`}
          mark={<TileIcon icon={Sparkles} of={{ kind: "skill", id: k.id }} />}
          title={<LocalizedText refKey={`skill:${k.id}:name`} fallback={k.name} />}
          subtitle={k.instructions.split("\n")[0]}
          dnd={dnd}
          audit={k}
          action={<TileActions sharing={{ visibility: k.visibility, path: `/skills/${k.id}`, onChanged: reload }} editTo={`${SKILLS}/${k.id}`} name={k.name} deletePath={`/skills/${k.id}`} deleteTitle={t("skill.delete_title")} deleteMessage={t("skill.delete_confirm", { name: k.name })} onDeleted={reload} onError={fail} />}
          meta={[
            <>
              <Wrench size={12} aria-hidden />
              {t("agent.tool_count", { count: k.tools.length + (k.builtin_tools?.length ?? 0) })}
            </>,
            ...(k.mcp_servers.length
              ? [
                  <>
                    <Network size={12} aria-hidden />
                    {t("skill.mcp_count", { count: k.mcp_servers.length })}
                  </>,
                ]
              : []),
            usedBy(t, k.used_by),
          ]}
        />
      )}
    />
  );
}

/** Usuwanie elementu biblioteki z potwierdzeniem; błąd (np. „używany przez…”) wraca do formularza. */
function DeleteAction({ label, title, message, path, back, onError }: { label: string; title: string; message: string; path: string; back: string; onError: (m: string) => void }) {
  const t = useT();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const remove = async () => {
    try {
      await api(path, { method: "DELETE" });
      navigate(back, { replace: true });
    } catch (e) {
      onError(humanMessage(e));
      setOpen(false);
    }
  };
  return (
    <>
      <Button variant="ghost" aria-label={label} onClick={() => setOpen(true)}>
        <Trash2 size={14} aria-hidden />
      </Button>
      <ConfirmDialog open={open} onOpenChange={setOpen} title={title} message={message} confirmLabel={t("common.delete")} onConfirm={remove} />
    </>
  );
}

/** Nowy skill (`/config/skills/new`) albo jego zmiana — zmiana działa od razu u wszystkich agentów. */
const COMMAND_SOURCE: PickerSource<{ id: string; name: string; description: string }> = { path: "/local-commands", toItem: (c) => ({ id: c.id, label: c.name, detail: c.id }) };
const KNOWLEDGE_SOURCE: PickerSource<LibraryKnowledge> = { path: "/knowledge", folderScope: "knowledge", toItem: (k) => ({ id: k.id, label: k.title, detail: k.kind, folder_id: k.folder_id, to: `/config/knowledge/${k.id}` }) };

export function SkillFormPage() {
  const t = useT();
  const navigate = useNavigate();
  const { skillId = "new" } = useParams();
  const [params] = useSearchParams();
  const editing = skillId !== "new";
  const [draft, setDraft] = useState<SkillInput>({ name: "", instructions: "", tools: [], mcp_servers: [], mcp_tool_filter: {}, knowledge: [], builtin_tools: [], builder: [], abpm_data: { enabled: false, objects: [] }, output_template: "" });
  const [usedByAgents, setUsedBy] = useState<{ id: string; name: string }[]>([]);
  const [issues, setIssues] = useState<ApiIssue[]>([]);
  const [errors, setErrors] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const { can } = useCurrentUser();
  const builtin = draft.builtin_tools ?? [];
  const scopes = draft.builder ?? [];
  /** komunikaty błędów walidacji dla ścieżek zaczynających się od jednego z przedrostków */
  const invalidAt = (...prefixes: string[]) => issues.filter((i) => prefixes.some((p) => i.path === p || i.path.startsWith(`${p}.`))).map((i) => i.message);
  /** usuwa ze skilla pozycje, które serwer uznał za nieistniejące (ścieżki błędów: tools.N, mcp_servers.N, knowledge.N, mcp_tool_filter.<serwer>.<narzędzie>) */
  const prune = (...prefixes: string[]) => {
    const hits = issues.filter((i) => prefixes.some((p) => i.path.startsWith(`${p}.`)));
    const at = (p: string) => new Set(hits.filter((i) => i.path.startsWith(`${p}.`)).map((i) => Number(i.path.split(".")[1])));
    const [badTools, badServers, badKnowledge] = [at("tools"), at("mcp_servers"), at("knowledge")];
    const filter = { ...(draft.mcp_tool_filter ?? {}) };
    for (const i of hits.filter((h) => h.path.startsWith("mcp_tool_filter."))) {
      const [, serverId = "", ...rest] = i.path.split(".");
      filter[serverId] = (filter[serverId] ?? []).filter((n) => n !== rest.join("."));
    }
    const servers = draft.mcp_servers.filter((_, n) => !badServers.has(n));
    for (const id of Object.keys(filter)) if (!servers.includes(id)) delete filter[id];
    setDraft({ ...draft, tools: draft.tools.filter((_, n) => !badTools.has(n)), mcp_servers: servers, mcp_tool_filter: filter, knowledge: draft.knowledge.filter((_, n) => !badKnowledge.has(n)) });
    setIssues((list) => list.filter((i) => !hits.includes(i)));
    setErrors([]);
  };
  const pruneAction = (...prefixes: string[]) => (invalidAt(...prefixes).length ? <Button onClick={() => prune(...prefixes)}>{t("skill.prune")}</Button> : undefined);
  const detach = (agent: { id: string; name: string }) =>
    api(`/agents/${agent.id}/links/skills/${skillId}`, { method: "DELETE" }).then(
      () => setUsedBy((list) => list.filter((a) => a.id !== agent.id)),
      (e: unknown) => setErrors([humanMessage(e)]),
    );

  const [audit, setAudit] = useState<AuditInfo | null>(null);
  const touched = useTouched();
  const show = useCallback((k: LibrarySkill) => {
    setDraft({ name: k.name, instructions: k.instructions, tools: k.tools, mcp_servers: k.mcp_servers, mcp_tool_filter: k.mcp_tool_filter ?? {}, knowledge: k.knowledge ?? [], builtin_tools: k.builtin_tools ?? [], builder: k.builder ?? [], abpm_data: k.abpm_data ?? { enabled: false, objects: [] }, output_template: k.output_template });
    setUsedBy(k.used_by_agents);
    setAudit(k);
    setIssues([]);
    setErrors([]);
    touched.reset();
  }, [touched]);
  const sync = useVersioned<LibrarySkill>({
    kind: "skill",
    id: editing ? skillId : null,
    load: () => api<LibrarySkill>(`/skills/${skillId}`),
    adopt: show,
    dirty: touched.dirty,
    same: setAudit,
    onError: (message) => setErrors([message]),
  });
  const { seen } = sync;
  useEffect(() => {
    if (!editing) return;
    api<LibrarySkill>(`/skills/${skillId}`).then(
      (k) => {
        seen(k);
        show(k);
      },
      (e: unknown) => setErrors([humanMessage(e)]),
    );
  }, [editing, skillId, seen, show]);

  const submit = async () => {
    setBusy(true);
    try {
      const saved = await sync.write((query) => api<{ id: string }>(editing ? `/skills/${skillId}${query}` : "/skills", { method: editing ? "PUT" : "POST", body: draft }));
      if (!saved) return false;
      if (editing) {
        setAudit(saved as unknown as LibrarySkill);
        setErrors([]);
        setIssues([]);
        touched.reset();
        return true;
      }
      const folder = params.get("folder");
      if (!editing && folder) await api(`/skills/${saved.id}/meta`, { method: "PATCH", body: { folder_id: folder } });
      navigate(folder ? `${SKILLS}?folder=${folder}` : SKILLS, { replace: true });
      return true;
    } catch (e) {
      setIssues(e instanceof ApiError ? e.issues : []);
      setErrors([humanMessage(e)]);
      return false;
    } finally {
      setBusy(false);
    }
  };

  const overwrite = async () => {
    if (await sync.rebase()) await submit();
  };

  // bez narzędzi i zakresów: to są uprawnienia, wybiera je człowiek
  useAssistantForm({
    saves: editing,
    fields: [
      textField("name", t("skill.name"), draft.name, (name) => setDraft((d) => ({ ...d, name })), { required: true }),
      textField("instructions", t("skill.instructions"), draft.instructions, (instructions) => setDraft((d) => ({ ...d, instructions }))),
      textField("output_template", t("skill.output"), draft.output_template, (output_template) => setDraft((d) => ({ ...d, output_template }))),
    ],
  });
  return (
    <div {...touched.props}>
    <FormPage
      title={editing ? draft.name || "…" : t("skill.new")}
      comments={editing && skillId ? { kind: "skill", id: skillId } : undefined}
      audit={audit ?? undefined}
      crumbs={[{ label: t("nav.skills"), to: SKILLS }]}
      cancelTo={SKILLS}
      autoSave={editing ? ((audit as { id?: string } | null)?.id === skillId ? draft : null) : undefined}
      submitLabel={editing ? undefined : t("agent.create")}
      onSubmit={submit}
      busy={busy}
      errors={errors}
      cardTitle={t("skill.section.basics")}
      collapseKey="skill.basics"
      below={
        <>
      <Card title={t("skill.tools")} icon={Wrench} collapseKey="skill.tools" invalid={invalidAt("tools")} actions={pruneAction("tools")}>
        <ServiceToolsPicker
          label={t("skill.tools")}
          addLabel={t("picker.add")}
          value={draft.tools}
          onChange={(tools) => setDraft({ ...draft, tools })}
          badge={() => null}
          small={(catalog) => {
            const groups = new Map<string, CatalogTool[]>();
            for (const tool of catalog) groups.set(tool.service_name, [...(groups.get(tool.service_name) ?? []), tool]);
            return (
              <>
                {[...groups.entries()].map(([service, tools]) => (
                  <div key={service} className="space-y-1">
                    <h3 className="text-xs font-medium">
                      <Link to={`/config/services/${tools[0]!.service_id}`} className="link">
                        {service}
                      </Link>
                    </h3>
                    <ToggleList
                      label={service}
                      items={tools.map((tool) => ({ key: tool.name, label: tool.title, to: `/config/services/${tool.service_id}/operations/${tool.operation}`, checked: draft.tools.some((r) => sameRef(r, tool)) }))}
                      onToggle={(name, on) => {
                        const tool = tools.find((x) => x.name === name);
                        if (!tool) return;
                        const ref = refOf(tool);
                        setDraft({ ...draft, tools: on ? [...draft.tools, ref] : draft.tools.filter((r) => !sameRef(r, ref)) });
                      }}
                    />
                  </div>
                ))}
              </>
            );
          }}
        />
      </Card>
      <Card title={t("skill.mcp_servers")} icon={Server} collapseKey="skill.mcp" invalid={invalidAt("mcp_servers", "mcp_tool_filter")} actions={pruneAction("mcp_servers", "mcp_tool_filter")}>
        <McpServersPicker
          servers={draft.mcp_servers.map((id) => ({ server_id: id, tools: draft.mcp_tool_filter?.[id] ?? null }))}
          required={new Map()}
          setServer={(id, next) => {
            const filter = { ...(draft.mcp_tool_filter ?? {}) };
            if (!next) {
              delete filter[id];
              setDraft({ ...draft, mcp_servers: draft.mcp_servers.filter((x) => x !== id), mcp_tool_filter: filter });
              return;
            }
            if (next.tools === null) delete filter[id];
            else filter[id] = next.tools;
            setDraft({ ...draft, mcp_servers: draft.mcp_servers.includes(id) ? draft.mcp_servers : [...draft.mcp_servers, id], mcp_tool_filter: filter });
          }}
        />
      </Card>
      <Card title={t("skill.knowledge")} icon={BookOpen} collapseKey="skill.knowledge" invalid={invalidAt("knowledge")} actions={pruneAction("knowledge")}>
        <PickerField
          label={t("skill.knowledge")}
          source={KNOWLEDGE_SOURCE}
          modalOnly
          value={draft.knowledge}
          onChange={(knowledge) => setDraft({ ...draft, knowledge })}
          empty={<EmptyLibrary text={t("empty.knowledge")} to="/config/knowledge/new" label={t("knowledge.new")} />}
          addLabel={t("picker.add")}
        />
      </Card>
      <Card title={t("skill.xbpm")} icon={Boxes} collapseKey="skill.xbpm">
        <Card title={t("skill.xbpm.builtin")} icon={Terminal} collapseKey="skill.builtin" info={t("skill.builtin_hint")} className="bg-bg">
          <ToggleList
            label={t("skill.xbpm.builtin")}
            items={BUILTIN_GROUPS.map((g) => ({ key: g, label: t(`agent.builtin.${g}`), checked: builtin.includes(g), disabled: !builtin.includes(g) && ((g === "shell" && !can("agent.shell")) || (g === "system" && !can("settings.manage"))) }))}
            onToggle={(g, on) => setDraft({ ...draft, builtin_tools: on ? [...builtin, g as BuiltinEntry] : builtin.filter((x) => x !== g) })}
          />
        </Card>
        {(can("command.manage") || builtin.some((x) => x.startsWith(COMMAND_PREFIX))) && <Card title={t("skill.commands")} icon={SquareTerminal} collapseKey="skill.commands" className="bg-bg">
            <PickerField
            label={t("skill.commands")}
            source={COMMAND_SOURCE}
            modalOnly
            value={builtin.filter((x) => x.startsWith(COMMAND_PREFIX)).map((x) => x.slice(COMMAND_PREFIX.length))}
            onChange={(ids) => setDraft({ ...draft, builtin_tools: [...builtin.filter((x) => !x.startsWith(COMMAND_PREFIX)), ...ids.map((id) => `${COMMAND_PREFIX}${id}` as BuiltinEntry)] })}
            empty={<p className="text-sm text-muted">{t("skill.commands.empty")}</p>}
            addLabel={t("skill.commands.add")}
          />
        </Card>}
        {(can("object.manage") || draft.abpm_data?.enabled) && <SkillAbpmDataCard value={draft.abpm_data} onChange={(abpm_data) => setDraft({ ...draft, abpm_data })} />}
        <Card title={t("skill.xbpm.dev")} icon={Hammer} collapseKey="skill.builder" info={t("agent.builder.warning")} className="bg-bg">
          {isGuideMode(scopes) &&<p className="text-xs text-muted">{t("agent.builder.guide")}</p>}
          <ToggleList
            label={t("skill.xbpm.dev")}
            items={(Object.keys(BUILDER_SCOPES) as BuilderScope[]).map((scope) => {
              const checked = scopes.includes(scope);
              return { key: scope, label: t(`agent.builder.${scope}`), checked, disabled: !checked && !can(BUILDER_SCOPES[scope]) };
            })}
            onToggle={(scope, on) => setDraft({ ...draft, builder: on ? [...scopes, scope as BuilderScope] : scopes.filter((x) => x !== scope) })}
          />
        </Card>
      </Card>
          <RelatedList label={t("library.used_by_names")} items={usedByAgents.map((a) => ({ ...a, kind: t("related.kind.agent"), to: `/agents/${a.id}`, onRemove: () => detach(a), removeLabel: t("library.detach", { name: a.name }) }))} />
        </>
      }
      extraActions={
        editing && (
          <>
            <PresenceMark kind="skill" id={skillId} />
            <ExportLink kind="skill" id={skillId} name={draft.name} />
          <DeleteAction
            label={t("skill.delete")}
            title={t("skill.delete_title")}
            message={t("skill.delete_confirm", { name: draft.name })}
            path={`/skills/${skillId}`}
            back={SKILLS}
            onError={(m) => setErrors([m])}
          />
          </>
        )
      }
    >
      <SyncNotice conflict={sync.conflict} stale={sync.stale} onLoad={() => void sync.reload()} onOverwrite={() => void overwrite()} />
      <InputField label={t("skill.name")} translateRef={editing ? `skill:${skillId}:name` : undefined} value={draft.name} onChange={(name) => setDraft({ ...draft, name })} required error={issues.find((i) => i.path === "name")?.message} />
      {editing && <IconField owner={{ kind: "skill", id: skillId }} fallback={<TileIcon icon={Sparkles} />} />}
      <Card title={t("skill.instructions")} icon={ScrollText} initialCollapsed={editing} summary={firstLine(draft.instructions)} invalid={invalidAt("instructions")}>
        <RichTextField label={t("skill.instructions")} value={draft.instructions} onChange={(instructions) => setDraft({ ...draft, instructions })} minRows={6} labelHidden />
      </Card>
      <Card title={t("skill.output")} icon={FileText} initialCollapsed={editing} summary={firstLine(draft.output_template)} invalid={invalidAt("output_template")}>
        <RichTextField label={t("skill.output")} value={draft.output_template} onChange={(output_template) => setDraft({ ...draft, output_template })} minRows={3} labelHidden />
      </Card>
    </FormPage>
    </div>
  );
}

/** pierwsza niepusta linia tekstu bez znaczników Markdown, jako podgląd zwiniętej sekcji */
function firstLine(md: string): string {
  const line = md.split("\n").find((l) => l.trim()) ?? "";
  return line.replace(/^[\s#>*\-\d.]+/, "").replace(/[*_`]/g, "").trim();
}

export function KnowledgePage() {
  const t = useT();
  const sourceKind = useSourceKind();
  return (
    <FolderView<LibraryKnowledge>
      base={KNOWLEDGE}
      scope="knowledge"
      transfer="knowledge"
      title={t("nav.knowledge")}
      emptyIcon={BookOpen}
      emptyText={t("empty.knowledge")}
      extraActions={() => (
        <LinkButton to={RELATIONS_SEARCH} variant="ghost">
          <Waypoints size={14} aria-hidden />
          {t("rel.title")}
        </LinkButton>
      )}
      searchLabel={t("knowledge.search")}
      kinds={{ of: (k) => k.kind, options: KINDS.map((k) => ({ value: k, label: t(`agent.knowledge.${k}`) })) }}
      newItem={{ to: `${KNOWLEDGE}/new`, label: t("knowledge.new") }}
      fetchItems={(scope) => api<{ items: LibraryKnowledge[] }>(`/knowledge${scope === "all" ? "" : `?scope=${scope}`}`).then((r) => r.items)}
      idOf={(k) => k.id}
      nameOf={(k) => k.title}
      folderOf={(k) => k.folder_id}
      metaPath={(k) => `/knowledge/${k.id}`}
      renderTile={(k, { dnd, reload, fail }) => <Tile audit={k} to={`${KNOWLEDGE}/${k.id}`} mark={<TileIcon icon={KIND_ICONS[k.kind]} of={{ kind: "knowledge", id: k.id }} />} title={k.title} subtitle={k.kind === "text" ? k.value.split("\n")[0] : k.kind === "files" ? undefined : k.value} meta={[sourceKind(k.kind, k.config), usedBy(t, k.used_by)]} dnd={dnd} action={<TileActions sharing={{ visibility: k.visibility, path: `/knowledge/${k.id}`, onChanged: reload }} editTo={`${KNOWLEDGE}/${k.id}`} name={k.title} deletePath={`/knowledge/${k.id}`} deleteTitle={t("knowledge.delete_title")} deleteMessage={t("knowledge.delete_confirm", { name: k.title })} onDeleted={reload} onError={fail} />} />}
    />
  );
}

export function KnowledgeFormPage() {
  const t = useT();
  const sourceKind = useSourceKind();
  const navigate = useNavigate();
  const { itemId = "new" } = useParams();
  const [params] = useSearchParams();
  const editing = itemId !== "new";
  const [draft, setDraft] = useState<KnowledgeInput>({ kind: "dir", title: "", value: "", credential_id: null });
  const [credentials, setCredentials] = useState<Credential[]>([]);
  const [usedByAgents, setUsedBy] = useState<{ id: string; name: string }[]>([]);
  const [issues, setIssues] = useState<ApiIssue[]>([]);
  const [errors, setErrors] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  /** zapisane źródło: indeks pokazuje stan z serwera, nie z formularza */
  const [saved, setSaved] = useState<LibraryKnowledge | null>(null);
  /** ustawienia wysyłamy tylko po zmianie, żeby nie nadpisać przepisu ułożonego przez serwer */
  const [configDirty, setConfigDirty] = useState(false);
  const [usedBySkills, setUsedBySkills] = useState<{ id: string; name: string }[]>([]);
  const detach = (agent: { id: string; name: string }) =>
    api(`/agents/${agent.id}/links/knowledge/${itemId}`, { method: "DELETE" }).then(
      () => setUsedBy((list) => list.filter((a) => a.id !== agent.id)),
      (e: unknown) => setErrors([humanMessage(e)]),
    );
  const detachSkill = (skill: { id: string; name: string }) =>
    api(`/skills/${skill.id}/links/knowledge/${itemId}`, { method: "DELETE" }).then(
      () => setUsedBySkills((list) => list.filter((x) => x.id !== skill.id)),
      (e: unknown) => setErrors([humanMessage(e)]),
    );

  useEffect(() => {
    if (draft.kind === "url" || draft.kind === "repo") {
      api<ApiPage<Credential>>("/credentials?limit=100").then(
        (page) => setCredentials(page.items),
        (e: unknown) => setErrors([humanMessage(e)]),
      );
    }
  }, [draft.kind]);

  const [audit, setAudit] = useState<AuditInfo | null>(null);
  const touched = useTouched();
  const show = useCallback((k: LibraryKnowledge) => {
    setDraft({ kind: k.kind, title: k.title, value: k.value, credential_id: k.credential_id, config: k.config });
    setSaved(k);
    setConfigDirty(false);
    setUsedBy(k.used_by_agents.filter((a) => a.via !== "skill"));
    setUsedBySkills(k.used_by_skills ?? []);
    setAudit(k);
    setIssues([]);
    setErrors([]);
    touched.reset();
  }, [touched]);
  const sync = useVersioned<LibraryKnowledge>({
    kind: "knowledge",
    id: editing ? itemId : null,
    load: () => api<LibraryKnowledge>(`/knowledge/${itemId}`),
    adopt: show,
    dirty: touched.dirty,
    same: setAudit,
    onError: (message) => setErrors([message]),
  });
  const { seen } = sync;
  useEffect(() => {
    if (!editing) return;
    api<LibraryKnowledge>(`/knowledge/${itemId}`).then(
      (k) => {
        seen(k);
        show(k);
      },
      (e: unknown) => setErrors([humanMessage(e)]),
    );
  }, [editing, itemId, seen, show]);

  const config = draft.config ?? DEFAULT_CONFIG;
  const indexed = INDEXED_KINDS.includes(draft.kind);
  const setConfig = (patch: Partial<KnowledgeConfig>) => {
    setConfigDirty(true);
    setDraft((d) => ({ ...d, config: { ...(d.config ?? DEFAULT_CONFIG), ...patch } }));
  };
  const credentialPicker = (
    <CredentialPicker
      label={t("knowledge.credential")}
      value={draft.credential_id ?? null}
      creds={credentials}
      onChange={(credential_id) => setDraft({ ...draft, credential_id })}
    />
  );

  const submit = async () => {
    setBusy(true);
    try {
      const body: KnowledgeInput = { ...draft, config: configDirty ? draft.config : undefined };
      const result = await sync.write((query) => api<{ id: string }>(editing ? `/knowledge/${itemId}${query}` : "/knowledge", { method: editing ? "PUT" : "POST", body }));
      if (!result) return false;
      if (editing) {
        const fresh = result as unknown as LibraryKnowledge;
        setSaved(fresh);
        setAudit(fresh);
        setErrors([]);
        setIssues([]);
        touched.reset();
        return true;
      }
      const folder = params.get("folder");
      if (!editing && folder) await api(`/knowledge/${result.id}/meta`, { method: "PATCH", body: { folder_id: folder } });
      // źródło systemu (MCP) jest puste, dopóki nie wybierze się treści
      // źródło systemu (MCP) i pliki są puste, dopóki nie wybierze się albo nie wgra treści
      if (!editing && ((draft.kind === "url" && config.mcp_server_id) || draft.kind === "files")) navigate(`${KNOWLEDGE}/${result.id}`, { replace: true });
      else navigate(folder ? `${KNOWLEDGE}?folder=${folder}` : KNOWLEDGE, { replace: true });
      return true;
    } catch (e) {
      setIssues(e instanceof ApiError ? e.issues : []);
      setErrors([humanMessage(e)]);
      return false;
    } finally {
      setBusy(false);
    }
  };
  const issue = (path: string) => issues.find((i) => i.path === path)?.message;
  // adresów i poświadczeń agent nie ustawia: tylko nazwa i treść źródła tekstowego
  useAssistantForm({
    saves: editing,
    fields: [
      textField("title", t("agent.knowledge.title"), draft.title, (title) => setDraft((d) => ({ ...d, title })), { required: true }),
      draft.kind === "text" && textField("text", t("agent.knowledge.text"), draft.value, (value) => setDraft((d) => ({ ...d, value }))),
    ],
  });

  const KindIcon = KIND_ICONS[draft.kind];

  const overwrite = async () => {
    if (await sync.rebase()) await submit();
  };

  return (
    <div {...touched.props}>
    <FormPage
      title={editing ? draft.title || "…" : t("knowledge.new")}
      comments={editing && itemId ? { kind: "knowledge", id: itemId } : undefined}
      audit={audit ?? undefined}
      crumbs={[{ label: t("nav.knowledge"), to: KNOWLEDGE }]}
      cancelTo={KNOWLEDGE}
      sections
      autoSave={editing ? (saved?.id === itemId ? [draft, configDirty] : null) : undefined}
      submitLabel={editing ? undefined : t("agent.create")}
      onSubmit={submit}
      busy={busy}
      errors={errors}
      below={
        <>
        {editing && saved && INDEXED_KINDS.includes(saved.kind) && (
          <SourceIndexPanel
            key={saved.updated_at}
            knowledgeId={itemId}
            kind={saved.kind}
            mcp={!!saved.config?.mcp_server_id}
            hasRecipe={!!config.recipe}
            dirtyAccess={config.mcp_server_id !== (saved.config?.mcp_server_id ?? "")}
            onRecipe={(recipe) => setDraft((d) => ({ ...d, config: { ...(d.config ?? DEFAULT_CONFIG), recipe } }))}
          />
        )}
        {editing && saved && <RelationsCard key={itemId} knowledgeId={itemId} />}
        <RelatedList
          label={t("library.used_by_names")}
          items={[
            ...usedBySkills.map((k) => ({ id: `skill-${k.id}`, kind: t("related.kind.skill"), name: k.name, to: `${SKILLS}/${k.id}`, onRemove: () => detachSkill(k), removeLabel: t("library.detach", { name: k.name }) })),
            ...usedByAgents.map((a) => ({ id: a.id, kind: t("related.kind.agent"), name: a.name, to: `/agents/${a.id}`, onRemove: () => detach(a), removeLabel: t("library.detach", { name: a.name }) })),
          ]}
        />
        </>
      }
      extraActions={
        editing && (
          <>
            <PresenceMark kind="knowledge" id={itemId} />
            <ExportLink kind="knowledge" id={itemId} name={draft.title} />
          <DeleteAction
            label={t("knowledge.delete")}
            title={t("knowledge.delete_title")}
            message={t("knowledge.delete_confirm", { name: draft.title })}
            path={`/knowledge/${itemId}`}
            back={KNOWLEDGE}
            onError={(m) => setErrors([m])}
          />
          </>
        )
      }
    >
      <SyncNotice conflict={sync.conflict} stale={sync.stale} onLoad={() => void sync.reload()} onOverwrite={() => void overwrite()} />
      <Card title={t("knowledge.section.basics")} collapseKey="knowledge.sections.basics">
        {editing ? (
          saved && (
            <p className="flex flex-wrap items-center gap-2 text-sm">
              <KindIcon size={16} className="shrink-0 text-accent" aria-hidden />
              <span className="text-muted">{t("agent.knowledge.kind")}:</span>
              <span className="font-medium">{sourceKind(saved.kind, saved.config)}</span>
            </p>
          )
        ) : (
          <Segmented<KnowledgeKind>
            label={t("agent.knowledge.kind")}
            value={draft.kind}
            onChange={(kind) => {
              if (config.mcp_server_id && kind !== "url") setConfig({ mcp_server_id: "", mcp_tools: [], recipe: null });
              if (config.writable && kind !== "dir") setConfig({ writable: false });
              setDraft((d) => ({ ...d, kind, credential_id: kind === "url" || kind === "repo" ? d.credential_id : null }));
            }}
            options={KINDS.map((k) => ({ value: k, label: t(`agent.knowledge.${k}`), icon: KIND_ICONS[k] }))}
          />
        )}
        <InputField label={t("agent.knowledge.title")} value={draft.title} onChange={(title) => setDraft({ ...draft, title })} required error={issue("title")} />
        {editing && <IconField owner={{ kind: "knowledge", id: itemId }} fallback={<TileIcon icon={KIND_ICONS[draft.kind]} />} />}
      </Card>
      <Card title={t("knowledge.section.config")} collapseKey="knowledge.sections.config">
        {draft.kind === "files" ? null : draft.kind === "text" ? (
          <TextArea label={t("agent.knowledge.text")} value={draft.value} onChange={(value) => setDraft({ ...draft, value })} rows={8} error={issue("value")} />
        ) : (
          <InputField label={t(`agent.knowledge.value.${draft.kind}`)} value={draft.value} onChange={(value) => setDraft({ ...draft, value })} required error={issue("value")} />
        )}
        {draft.kind === "dir" && (
          <Switch checked={Boolean(config.writable)} onChange={(writable) => setConfig({ writable })} label={t("agent.knowledge.writable")} info={t("agent.knowledge.writable.info")} />
        )}
        {draft.kind === "repo" && credentialPicker}
        {draft.kind === "url" && (
          <AddressAccessFields config={config} onChange={setConfig} credential={credentialPicker} onUseMcp={() => setDraft((d) => ({ ...d, credential_id: null }))} />
        )}
        {draft.kind === "files" && <FileLimitsFields config={config} onChange={setConfig} />}
        {indexed && <IndexSettingsFields config={config} onChange={setConfig} checks={draft.kind !== "files"} />}
      </Card>
    </FormPage>
    </div>
  );
}
