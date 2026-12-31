// SPDX-License-Identifier: LicenseRef-ABPM
import type { AuditInfo } from "@/modules/design_system";
import { ChevronDown, ChevronRight, Download, Globe, KeyRound, Network, Plug, Puzzle, RefreshCw, Terminal, Trash2, Upload, Wrench } from "lucide-react";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { Alert, AuditCard, Button, Card, ConfirmDialog, ExportLink, FolderView, FormPage, InputField, LinkButton, RelatedList, Segmented, TextArea, Tile, TileActions, TileIcon, type TileDnd, IconField, Page } from "@/modules/design_system";
import { AdvancedOnly } from "@/modules/shell";
import { useCurrentUser } from "@/modules/shell/CurrentUser";
import { api, ApiError, humanMessage, type ApiIssue, type Page as Paged } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { isBroker } from "./BrokerPages";
import { CredentialPicker } from "./CredentialPicker";
import type { Credential } from "./credentialKinds";
import type { ServiceItem } from "./servicesApi";

export interface CatalogTool {
  name: string;
  title: string;
  description: string;
  read_only: boolean;
  service_id: string;
  /** brak = środowisko domyślne usługi */
  environment?: string;
  service_name: string;
  operation: string;
  input_schema: Record<string, unknown>;
}

interface Catalog {
  items: CatalogTool[];
  builtins: { name: string; description: string; read_only: boolean }[];
  server_url: string;
}

export interface McpServerItem extends AuditInfo {
  id: string;
  visibility?: "private" | "public";
  name: string;
  /** `addon`: serwer obsługuje dodatek (`command` to dodatek, `args[0]` element), zmienia się go w dodatku */
  transport: "stdio" | "http" | "addon";
  command: string | null;
  args: string[];
  env_names: string[];
  url: string | null;
  credential_id: string | null;
  folder_id?: string | null;
  tools: { name: string; description: string; read_only: boolean }[];
  discovered_at: string | null;
  last_error: string | null;
}

type Transport = "stdio" | "http";

function ReadOnly() {
  const t = useT();
  return <span className="shrink-0 rounded bg-success/10 px-1.5 py-0.5 text-[10px] text-success">{t("svc.read_only")}</span>;
}

/** `KLUCZ=wartość` w osobnych wierszach → obiekt; puste wiersze pomijane. */
export function parseEnv(text: string): Record<string, string> {
  const out: Record<string, string> = {};
  for (const line of text.split(/\r?\n/)) {
    const i = line.indexOf("=");
    if (i > 0) out[line.slice(0, i).trim()] = line.slice(i + 1);
  }
  return out;
}


function ToolTiles({ tools }: { tools: McpServerItem["tools"] }) {
  const t = useT();
  return (
    <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3" aria-label={t("mcp.tools")}>
      {tools.map((tool) => (
        <li key={tool.name} title={tool.description} className="flex min-w-0 flex-col gap-2 rounded-lg border border-border bg-raised/40 p-3 transition-colors hover:border-accent/40">
          <div className="flex items-center gap-2">
            <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-accent/10 text-accent">
              <Wrench size={14} aria-hidden />
            </span>
            <span className="min-w-0 flex-1 truncate font-mono text-sm font-medium">{tool.name}</span>
            {tool.read_only ? <ReadOnly /> : <span className="shrink-0 rounded bg-warning/10 px-1.5 py-0.5 text-[10px] text-warning">{t("mcp.write")}</span>}
          </div>
          {tool.description && <p className="line-clamp-3 text-xs text-muted">{tool.description}</p>}
        </li>
      ))}
    </ul>
  );
}

/**
 * Serwer MCP (podwidok `/config/mcp/new` albo `/config/mcp/:serverId`): polecenie albo adres; adres może wymagać
 * istniejącego poświadczenia. Zapis od razu wczytuje narzędzia.
 * Przy zmianie puste zmienne środowiskowe = bez zmian (wartości nie wracają z serwera).
 */
export function McpServerFormPage() {
  const t = useT();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const { serverId } = useParams();
  const editing = !!serverId && serverId !== "new";
  const [loaded, setLoaded] = useState<McpServerItem | null>(null);
  const [name, setName] = useState("");
  const { can } = useCurrentUser();
  const mayStdio = can("server.execute");
  const [transport, setTransport] = useState<Transport>(mayStdio ? "stdio" : "http");
  const [command, setCommand] = useState("");
  const [args, setArgs] = useState("");
  const [env, setEnv] = useState("");
  const [url, setUrl] = useState("");
  const [credId, setCredId] = useState("");
  const [creds, setCreds] = useState<Credential[]>([]);
  const [usedByAgents, setUsedByAgents] = useState<{ id: string; name: string; direct?: boolean }[]>([]);
  const [usedBySkills, setUsedBySkills] = useState<{ id: string; name: string }[]>([]);
  const [issues, setIssues] = useState<ApiIssue[]>([]);
  const [errors, setErrors] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const folder = params.get("folder") ?? loaded?.folder_id ?? null;
  const back = folder ? `/config/mcp?folder=${folder}` : "/config/mcp";

  useEffect(() => {
    api<Paged<Credential>>("/credentials?limit=100").then((r) => setCreds(r.items), () => setCreds([]));
  }, []);
  useEffect(() => {
    if (!editing) return;
    api<{ items: McpServerItem[] }>("/mcp/servers").then(
      (r) => {
        const srv = r.items.find((x) => x.id === serverId);
        if (!srv) return setErrors([t("errors.not_found")]);
        setLoaded(srv);
        if (srv.last_error) setErrors([srv.last_error]);
        setName(srv.name);
        if (srv.transport !== "addon") setTransport(srv.transport);
        setCommand(srv.command ?? "");
        setArgs(srv.args.join("\n"));
        setUrl(srv.url ?? "");
        setCredId(srv.credential_id ?? "");
      },
      (e: unknown) => setErrors([humanMessage(e)]),
    );
  }, [editing, serverId, t]);
  useEffect(() => {
    if (!editing) return;
    api<{ used_by_agents: { id: string; name: string; direct?: boolean }[]; used_by_skills?: { id: string; name: string }[] }>(`/agents/mcp-servers/${serverId}/usage`).then(
      (result) => {
        setUsedByAgents(result.used_by_agents.filter((a) => a.direct !== false));
        setUsedBySkills(result.used_by_skills ?? []);
      },
      (e: unknown) => setErrors([humanMessage(e)]),
    );
  }, [editing, serverId]);

  const detachSkill = (skill: { id: string; name: string }) =>
    api(`/skills/${skill.id}/links/mcp_servers/${serverId}`, { method: "DELETE" }).then(
      () => setUsedBySkills((list) => list.filter((x) => x.id !== skill.id)),
      (e: unknown) => setErrors([humanMessage(e)]),
    );
  const detachAgent =(agent: { id: string; name: string }) =>
    api(`/agents/${agent.id}/links/mcp_servers/${serverId}`, { method: "DELETE" }).then(
      () => setUsedByAgents((list) => list.filter((a) => a.id !== agent.id)),
      (e: unknown) => setErrors([humanMessage(e)]),
    );
  const issue = (path: string) => issues.find((i) => i.path === path)?.message;
  const submit = async () => {
    setBusy(true);
    setIssues([]);
    try {
      const credential = credId || null;
      const lines = args.split(/\r?\n/).map((a) => a.trim()).filter(Boolean);
      const body =
        transport === "stdio"
          ? { name, transport, command, args: lines, ...(editing && !env.trim() ? {} : { env: parseEnv(env) }) }
          : { name, transport, url, credential_id: credential };
      let saved: McpServerItem;
      if (editing) saved = await api<McpServerItem>(`/mcp/servers/${serverId}`, { method: "PUT", body });
      else {
        saved = await api<McpServerItem>("/mcp/servers", { method: "POST", body });
        if (folder) await api(`/mcp/servers/${saved.id}/meta`, { method: "PATCH", body: { folder_id: folder } });
      }
      if (saved?.last_error) {
        // Serwer jest zapisany, ale narzędzi nie udało się wczytać: zostajemy w formularzu z przyczyną.
        setErrors([saved.last_error]);
        if (!editing) navigate(`/config/mcp/${saved.id}${folder ? `?folder=${folder}` : ""}`, { replace: true });
        return;
      }
      navigate(back, { replace: true });
    } catch (e) {
      setIssues(e instanceof ApiError ? e.issues : []);
      setErrors([humanMessage(e)]);
    } finally {
      setBusy(false);
    }
  };

  const remove = async () => {
    try {
      await api(`/mcp/servers/${serverId}`, { method: "DELETE" });
      navigate(back, { replace: true });
    } catch (e) {
      setErrors([humanMessage(e)]);
      setDeleting(false);
    }
  };

  if (editing && !loaded && !errors.length) return null;
  const related = loaded && (
    <>
      {loaded.tools.length > 0 && (
        <Card title={`${t("mcp.tools")} (${loaded.tools.length})`} icon={Wrench} collapseKey="mcp.server_tools">
          <ToolTiles tools={loaded.tools} />
        </Card>
      )}
    </>
  );
  const usedBy = (
    <>
      <RelatedList label={t("library.used_by_names")} items={[
        ...usedBySkills.map((k) => ({ id: `skill-${k.id}`, kind: t("related.kind.skill"), name: k.name, to: `/config/skills/${k.id}`, onRemove: () => detachSkill(k), removeLabel: t("library.detach", { name: k.name }) })),
        ...usedByAgents.map((a) => ({ id: a.id, kind: t("related.kind.agent"), name: a.name, to: `/agents/${a.id}`, onRemove: () => detachAgent(a), removeLabel: t("library.detach", { name: a.name }) })),
      ]} />
      <ConfirmDialog open={deleting} onOpenChange={setDeleting} title={t("mcp.delete_title")} message={t("mcp.delete_confirm", { name: loaded?.name ?? "" })} confirmLabel={t("common.delete")} onConfirm={remove} />
    </>
  );
  if (loaded?.transport === "addon")
    return (
      <Page
        title={loaded.name}
        comments={{ kind: "mcp", id: loaded.id }}
        crumbs={[{ label: t("nav.mcp"), to: "/config/mcp" }]}
        actions={
          <>
            <Button variant="ghost" aria-label={t("mcp.delete", { name: loaded.name })} onClick={() => setDeleting(true)}>
              <Trash2 size={14} aria-hidden />
            </Button>
            <LinkButton to={`/addons/${loaded.command}/${loaded.args[0] ?? ""}`} variant="primary">
              <Puzzle size={14} aria-hidden />
              {t("mcp.open_in_addon")}
            </LinkButton>
          </>
        }
      >
        {errors.length > 0 && <Alert>{errors.join(" ")}</Alert>}
        <Card title={t("mcp.addon_server")} info={t("mcp.addon_managed")} collapseKey="mcp.addon_server">
          <p className="text-sm font-medium">{loaded.name}</p>
          <IconField owner={{ kind: "mcp", id: loaded.id }} fallback={<TileIcon icon={Puzzle} />} />
        </Card>
        {related}
        {usedBy}
        <AuditCard audit={loaded} />
      </Page>
    );
  return (
    <FormPage
      title={editing ? (loaded?.name ?? "") : t("mcp.add")}
      comments={editing && loaded ? { kind: "mcp", id: loaded.id } : undefined}
      audit={loaded ?? undefined}
      crumbs={[{ label: t("nav.mcp"), to: "/config/mcp" }]}
      cancelTo={back}
      onSubmit={submit}
      busy={busy}
      errors={errors}
      submitLabel={t("mcp.save_and_discover")}
      extraActions={
        !editing ? (
          <LinkButton to="/config/mcp/catalog">
            <Plug size={14} aria-hidden />
            {t("mcpcat.pick_ready")}
          </LinkButton>
        ) : loaded && (
          <>
            <ExportLink kind="mcp" id={loaded.id} name={loaded.name} />
            <Button variant="ghost" aria-label={t("mcp.delete", { name: loaded.name })} onClick={() => setDeleting(true)}>
              <Trash2 size={14} aria-hidden />
            </Button>
          </>
        )
      }
      below={
        <>
          {related}
          {usedBy}
        </>
      }
    >
      <Card title={t("mcp.section.basics")} collapseKey="mcp.sections.basics">
        <InputField label={t("mcp.name")} value={name} onChange={setName} required error={issue("name")} />
        {editing && serverId && <IconField owner={{ kind: "mcp", id: serverId }} fallback={<TileIcon icon={transport === "stdio" ? Terminal : Globe} />} />}
      </Card>
      <Card title={t("mcp.section.config")} collapseKey="mcp.sections.config">
        <Segmented<Transport>
          label={t("mcp.transport")}
          value={transport}
          onChange={setTransport}
          options={[
            ...(mayStdio || transport === "stdio" ? [{ value: "stdio" as const, label: t("mcp.transport.stdio"), icon: Terminal }] : []),
            { value: "http", label: t("mcp.transport.http"), icon: Globe },
          ]}
        />
        {transport === "stdio" ? (
          <>
            {!mayStdio && <p className="text-sm text-muted">{t("mcp.stdio_admin")}</p>}
            <InputField label={t("mcp.command")} value={command} onChange={setCommand} placeholder="npx" required error={issue("command")} />
            <TextArea label={t("mcp.args")} value={args} onChange={setArgs} rows={3} mono placeholder={"@playwright/mcp@latest"} error={issue("args")} />
            <TextArea
              label={t("mcp.env")}
              value={env}
              onChange={setEnv}
              rows={2}
              mono
              placeholder={loaded?.env_names.length ? t("mcp.env_keep", { names: loaded.env_names.join(", ") }) : "API_KEY=…"}
              error={issue("env")}
            />
          </>
        ) : (
          <>
            <InputField label={t("mcp.url")} type="url" value={url} onChange={setUrl} placeholder="https://…/mcp" required error={issue("url")} />
            <CredentialPicker label={t("mcp.auth")} value={credId || null} creds={creds} onChange={(id) => setCredId(id ?? "")} />
          </>
        )}
      </Card>
    </FormPage>
  );
}

function ServerTile({ server, dnd, reload, fail }: { server: McpServerItem; dnd: TileDnd; reload: () => Promise<void>; fail: (m: string) => void }) {
  const t = useT();
  const [busy, setBusy] = useState(false);
  const refresh = async () => {
    setBusy(true);
    try {
      await api(`/mcp/servers/${server.id}/discover`, { method: "POST" });
      await reload();
    } catch (e) {
      fail(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Tile
      to={`/config/mcp/${server.id}`}
      mark={<TileIcon icon={server.transport === "stdio" ? Terminal : server.transport === "addon" ? Puzzle : Globe} of={{ kind: "mcp", id: server.id }} />}
      title={server.name}
      subtitle={server.last_error ?? t("mcp.tool_count", { count: server.tools.length })}
      dnd={dnd}
      audit={server}
      meta={server.credential_id ? [<><KeyRound size={12} aria-hidden />{t("mcp.has_credential")}</>] : undefined}
      action={
        <TileActions
          sharing={{ visibility: server.visibility, path: `/mcp/servers/${server.id}`, onChanged: reload }}
          editTo={`/config/mcp/${server.id}`}
          name={server.name}
          deletePath={`/mcp/servers/${server.id}`}
          deleteTitle={t("mcp.delete_title")}
          deleteMessage={t("mcp.delete_confirm", { name: server.name })}
          onDeleted={reload}
          onError={fail}
          extra={
            <Button variant="ghost" busy={busy} aria-label={t("mcp.refresh", { name: server.name })} className="h-7 w-7 p-0" onClick={() => void refresh()}>
              <RefreshCw size={14} aria-hidden className={busy ? "animate-spin" : undefined} />
            </Button>
          }
        />
      }
    />
  );
}

const GROUPS_PER_PAGE = 10;

/** Grupa narzędzi zwinięta domyślnie; nagłówek rozwija listę, a odnośnik (gdy jest) prowadzi do źródła narzędzi. */
function ToolGroup({ title, count, to, testId, children }: { title: string; count?: number; to?: string; testId?: string; children: ReactNode }) {
  const t = useT();
  const [open, setOpen] = useState(false);
  return (
    <div className="space-y-1" data-testid={testId}>
      <div className="flex items-center gap-1.5">
        <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className="flex min-w-0 flex-1 items-center gap-1.5 text-left text-xs font-medium text-muted hover:text-text">
          {open ? <ChevronDown size={12} aria-hidden /> : <ChevronRight size={12} aria-hidden />}
          <Plug size={12} aria-hidden />
          <span className="truncate">{title}</span>
          {count !== undefined && <span className="tabular-nums">({count})</span>}
        </button>
        {to && (
          <Link to={to} className="text-xs link">
            {t("mcp.open_service")}
          </Link>
        )}
      </div>
      {open && <ul className="divide-y divide-border">{children}</ul>}
    </div>
  );
}

export function McpPage() {
  const t = useT();
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [idle, setIdle] = useState<ServiceItem[]>([]);

  useEffect(() => {
    api<Catalog>("/mcp/tools").then(
      (c) => {
        setCatalog(c);
        // usługi bez włączonych operacji nie dają narzędzi — pokazujemy je z podpowiedzią (best effort)
        api<Paged<ServiceItem>>("/services?limit=100").then(
          (p) => setIdle(p.items.filter((x) => x.enabled_count === 0)),
          () => setIdle([]),
        );
      },
      (e: unknown) => setError(humanMessage(e)),
    );
  }, []);

  const groups = useMemo(() => {
    const out = new Map<string, CatalogTool[]>();
    for (const tool of catalog?.items ?? []) out.set(tool.service_name, [...(out.get(tool.service_name) ?? []), tool]);
    return [...out.entries()];
  }, [catalog]);

  const [groupPage, setGroupPage] = useState(0);
  const pagedGroups = groups.slice(groupPage * GROUPS_PER_PAGE, (groupPage + 1) * GROUPS_PER_PAGE);
  const builtins = catalog?.builtins ?? [];
  const builtinGroups = [
    { key: "builder", testId: "mcp-builder-tools", title: t("mcp.builder_tools"), items: builtins.filter((b) => b.name.startsWith("builder_")) },
    { key: "memory", testId: "mcp-memory-tools", title: t("mcp.memory_tools"), items: builtins.filter((b) => !b.name.startsWith("builder_")) },
  ].filter((g) => g.items.length > 0);

  const abpmTools = (
    <div className="space-y-4">
      {error && <Alert>{error}</Alert>}
      <Card title={t("mcp.abpm_tools")} icon={Network}>
        <AdvancedOnly>
          {catalog && <p className="break-all font-mono text-xs text-muted" data-testid="mcp-url">{catalog.server_url}</p>}
        </AdvancedOnly>
        {idle.length > 0 && (
          <ul className="space-y-1" data-testid="mcp-idle-services">
            {idle.map((svc) => (
              <li key={svc.id} className="text-sm text-muted">
                <Plug size={12} aria-hidden className="mr-1 inline" />
                {t("mcp.service_no_ops", { name: svc.name })}{" "}
                <Link to={svc.operation_count === 0 ? `/config/services/${svc.id}/operations/new` : `/config/services/${svc.id}`} className="link">
                  {svc.operation_count === 0 ? t(isBroker(svc) ? "svc.broker.operation_add" : "svc.operation.add") : t("svc.operations")}
                </Link>
              </li>
            ))}
          </ul>
        )}
        {catalog && groups.length === 0 && (
          <p className="text-sm text-muted">
            {t("mcp.no_tools")}{" "}
            <Link to="/config/services" className="link">
              {t("svc.add")}
            </Link>
          </p>
        )}
        {catalog &&
          builtinGroups.map((g) => (
            <ToolGroup key={g.key} testId={g.testId} title={g.title}>
              {g.items.map((b) => (
                <li key={b.name} className="flex items-start gap-2 py-1.5 text-sm">
                  <span className="min-w-0 flex-1 break-words">{b.description}</span>
                  <AdvancedOnly inline>
                    <span className="hidden shrink-0 font-mono text-xs text-muted sm:inline">{b.name}</span>
                  </AdvancedOnly>
                  <span className="shrink-0 text-xs text-muted">{b.read_only ? t("mcp.read_only") : t("mcp.write")}</span>
                </li>
              ))}
            </ToolGroup>
          ))}
        {pagedGroups.map(([service, tools]) => (
          <ToolGroup key={service} title={service} count={tools.length} to={`/config/services/${tools[0]!.service_id}`}>
            {tools.map((tool) => (
              <li key={tool.name} className="flex items-start gap-2 py-1.5 text-sm">
                <Link to={`/config/services/${tool.service_id}/operations/${tool.operation}`} className="min-w-0 flex-1 break-words link">
                  {tool.title}
                </Link>
                <AdvancedOnly inline>
                  <span className="hidden shrink-0 font-mono text-xs text-muted sm:inline">{tool.name}</span>
                </AdvancedOnly>
                {tool.read_only && <ReadOnly />}
              </li>
            ))}
          </ToolGroup>
        ))}
        {groups.length > GROUPS_PER_PAGE && (
          <div className="flex items-center justify-between gap-2 pt-1 text-xs text-muted">
            <Button variant="ghost" disabled={groupPage === 0} onClick={() => setGroupPage(groupPage - 1)}>
              {t("mcp.prev_page")}
            </Button>
            <span>{t("picker.range", { from: groupPage * GROUPS_PER_PAGE + 1, to: groupPage * GROUPS_PER_PAGE + pagedGroups.length, total: groups.length })}</span>
            <Button variant="ghost" disabled={(groupPage + 1) * GROUPS_PER_PAGE >= groups.length} onClick={() => setGroupPage(groupPage + 1)}>
              {t("mcp.next_page")}
            </Button>
          </div>
        )}
      </Card>
    </div>
  );

  return (
    <FolderView<McpServerItem>
      base="/config/mcp"
      scope="mcp"
      title={t("nav.mcp")}
      emptyIcon={Terminal}
      emptyText={t("empty.mcp")}
      searchLabel={t("mcp.search")}
      newItem={{ to: "/config/mcp/new", label: t("mcp.add") }}
      fetchItems={(scope) => api<{ items: McpServerItem[] }>(`/mcp/servers${scope === "all" ? "" : `?scope=${scope}`}`).then((r) => r.items)}
      idOf={(x) => x.id}
      nameOf={(x) => x.name}
      folderOf={(x) => x.folder_id}
      metaPath={(x) => `/mcp/servers/${x.id}`}
      extraActions={() => (
        <>
          <LinkButton to="/config/mcp/catalog">
            <Plug size={14} aria-hidden />
            {t("mcpcat.open")}
          </LinkButton>
          <LinkButton to="/config/mcp/import">
            <Upload size={14} aria-hidden />
            {t("transfer.import")}
          </LinkButton>
          <a href="/api/mcp/servers/export" download="mcp.json" className="inline-flex items-center justify-center gap-2 rounded-md px-3 py-1.5 text-sm font-medium text-muted hover:bg-raised hover:text-text">
            <Download size={14} aria-hidden />
            {t("transfer.export")}
          </a>
        </>
      )}
      footer={abpmTools}
      renderTile={(x, ctx) => <ServerTile server={x} {...ctx} />}
    />
  );
}
