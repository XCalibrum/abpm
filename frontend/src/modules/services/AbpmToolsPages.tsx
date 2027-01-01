// SPDX-License-Identifier: LicenseRef-ABPM
import { ArrowUpRight, Boxes, Hammer, KeyRound, Plug, Wrench } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { Link, useParams } from "react-router-dom";
import { Alert, AuditCard, Card, FolderView, LinkButton, Page, ProgressIndicator, RelatedList, Tile, TileIcon, type AuditInfo, type Scope } from "@/modules/design_system";
import { AdvancedOnly } from "@/modules/shell";
import { api, ApiError, humanMessage, type Page as Paged } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { LocalizedText } from "@/shared/LocalizedText";
import type { Credential } from "./credentialKinds";
import { ReadOnly, type Catalog, type CatalogTool } from "./McpPage";
import { ABPM_TOOLS, McpTabs } from "./McpTabs";
import { ENVIRONMENTS, hostOf, type ServiceItem } from "./servicesApi";
import { EnvironmentBadge, serviceKind } from "./ServicesPage";

type Builtin = Catalog["builtins"][number];

/** Zestaw Narzędzi XBPM na liście: jedna usługa albo grupa wbudowana (`builder`, `builtin`). */
interface Toolset extends AuditInfo {
  id: string;
  name: string;
  visibility?: "private" | "public";
  /** brak = grupa wbudowana albo usługa, której szczegółów nie wolno czytać */
  service?: ServiceItem;
  builtin?: boolean;
  count: number;
}

const builtinSet = (b: Builtin) => (b.name.startsWith("builder_") ? "builder" : "builtin");
const BUILTIN = {
  builder: { icon: Hammer, title: "mcp.builder_tools" },
  builtin: { icon: Boxes, title: "mcp.abpm.builtin_tools" },
} as const;
const isBuiltin = (id: string): id is keyof typeof BUILTIN => id === "builder" || id === "builtin";

async function allServices(scope: Scope): Promise<ServiceItem[]> {
  const out: ServiceItem[] = [];
  for (;;) {
    const page = await api<Paged<ServiceItem>>(`/services?limit=100&offset=${out.length}${scope === "all" ? "" : `&scope=${scope}`}`);
    out.push(...page.items);
    if (page.items.length === 0 || out.length >= page.total) return out;
  }
}

/** Narzędzia XBPM jako kafelki: usługi (także bez włączonych operacji) i grupy wbudowane. Tylko do odczytu. */
export function AbpmToolsPage() {
  const t = useT();
  const [url, setUrl] = useState("");

  const fetchItems = async (scope: Scope): Promise<Toolset[]> => {
    const catalog = await api<Catalog>("/mcp/tools");
    setUrl(catalog.server_url);
    let services: Toolset[];
    try {
      services = (await allServices(scope)).map((s) => ({ ...s, service: s, count: s.enabled_count }));
    } catch {
      // bez prawa do usług zostaje to, co wynika z samego spisu narzędzi
      const byId = new Map<string, Toolset>();
      for (const tool of catalog.items) {
        const set = byId.get(tool.service_id) ?? { id: tool.service_id, name: tool.service_name, count: 0 };
        byId.set(tool.service_id, { ...set, count: set.count + 1 });
      }
      services = [...byId.values()];
    }
    const builtins = (["builder", "builtin"] as const)
      .map((id) => ({ id, name: t(BUILTIN[id].title), builtin: true, count: catalog.builtins.filter((b) => builtinSet(b) === id).length }))
      .filter((set) => set.count > 0);
    return [...builtins, ...services];
  };

  return (
    <FolderView<Toolset>
      base={ABPM_TOOLS}
      scope="services"
      folders={false}
      readOnly
      header={<McpTabs value="abpm" />}
      title={t("nav.mcp")}
      emptyIcon={Wrench}
      emptyText={t("mcp.no_tools")}
      searchLabel={t("mcp.abpm.search")}
      newItem={{ to: "/config/services/new", label: t("svc.add") }}
      kinds={{
        of: (x) => (x.builtin ? "builtin" : x.service ? serviceKind(x.service.format) : ""),
        options: [
          { value: "rest", label: "REST" },
          { value: "soap", label: "SOAP" },
          { value: "kafka", label: t("trigger.kind.kafka") },
          { value: "rabbitmq", label: t("trigger.kind.rabbitmq") },
          { value: "system", label: t("svc.source.system") },
          { value: "builtin", label: t("mcp.abpm.builtin") },
        ],
      }}
      fetchItems={fetchItems}
      idOf={(x) => x.id}
      nameOf={(x) => x.name}
      folderOf={() => null}
      metaPath={(x) => `/services/${x.id}`}
      footer={
        <AdvancedOnly>
          {url && (
            <p className="break-all text-xs text-muted">
              {t("mcp.abpm.server_url")}: <span className="font-mono" data-testid="mcp-url">{url}</span>
            </p>
          )}
        </AdvancedOnly>
      }
      renderTile={(x) => (
        <Tile
          to={`${ABPM_TOOLS}/${x.id}`}
          mark={isBuiltin(x.id) ? <TileIcon icon={BUILTIN[x.id].icon} /> : <TileIcon icon={Plug} of={{ kind: "service", id: x.id }} />}
          title={x.service ? <LocalizedText refKey={`service:${x.id}:name`} fallback={x.name} /> : x.name}
          subtitle={x.count === 0 ? t("mcp.abpm.no_ops") : x.service ? hostOf(x.service.base_url) : t("mcp.tool_count", { count: x.count })}
          audit={x.service}
          meta={
            x.service && [
              <EnvironmentBadge key="env" environment={x.service.settings.mock ? "local" : x.service.settings.active_environment} />,
              <>
                <Wrench size={12} aria-hidden />
                {t("mcp.tool_count", { count: x.count })}
              </>,
              ...(x.service.credential_id
                ? [
                    <>
                      <KeyRound size={12} aria-hidden />
                      {t("mcp.has_credential")}
                    </>,
                  ]
                : []),
            ]
          }
        />
      )}
    />
  );
}

interface ToolRow {
  name: string;
  /** brak = narzędzie wbudowane, przedstawia je opis */
  title?: string;
  description: string;
  read_only: boolean;
  to?: string;
  /** wariant środowiska (np. „CRM · Testowe”) */
  variant?: string;
}

function ReadOnlyTools({ tools }: { tools: ToolRow[] }) {
  const t = useT();
  return (
    <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3" aria-label={t("mcp.abpm.tools")}>
      {tools.map((tool) => (
        <li key={tool.name} title={tool.description} className="flex min-w-0 flex-col gap-2 rounded-lg border border-border bg-raised/40 p-3">
          <div className="flex items-center gap-2">
            <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-accent/10 text-accent">
              <Wrench size={14} aria-hidden />
            </span>
            <span className="min-w-0 flex-1 break-words text-sm font-medium">
              {tool.to ? (
                <Link to={tool.to} className="link">
                  {tool.title}
                </Link>
              ) : (
                tool.title
              )}
            </span>
            {tool.read_only ? <ReadOnly /> : <span className="shrink-0 rounded bg-warning/10 px-1.5 py-0.5 text-[10px] text-warning">{t("mcp.write")}</span>}
          </div>
          {tool.variant && <p className="text-xs text-muted">{tool.variant}</p>}
          <AdvancedOnly inline>
            <span className="truncate font-mono text-xs text-muted">{tool.name}</span>
          </AdvancedOnly>
          {tool.description && <p className={tool.title ? "line-clamp-3 text-xs text-muted" : "line-clamp-6 text-sm"}>{tool.description}</p>}
        </li>
      ))}
    </ul>
  );
}

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <>
      <dt className="text-muted">{label}</dt>
      <dd className="min-w-0 break-words">{children}</dd>
    </>
  );
}

const DL = "grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-sm";

/** Konfiguracja usługi w podglądzie: to, co decyduje, dokąd i z czym idzie wywołanie. Bez sekretów. */
function ServiceConfig({ service, credentials }: { service: ServiceItem; credentials: Credential[] }) {
  const t = useT();
  const cfg = service.settings;
  const credential = (id: string | null) => (id ? (credentials.find((c) => c.id === id)?.name ?? t("mcp.has_credential")) : t("svc.cred.none"));
  const headers = Object.keys(cfg.headers ?? {});
  const environments = ENVIRONMENTS.filter((e) => cfg.environments?.[e]?.base_url || cfg.environments?.[e]?.credential_id);
  const kind = serviceKind(service.format);
  return (
    <dl className={DL}>
      <Row label={t("mcp.abpm.type")}>{kind === "rest" ? "REST" : kind === "soap" ? "SOAP" : t(`trigger.kind.${kind}`)}</Row>
      <Row label={t("mcp.abpm.address")}>{service.base_url}</Row>
      <Row label={t("mcp.abpm.credential")}>{credential(service.credential_id)}</Row>
      <Row label={t("svc.environment.active")}>
        <EnvironmentBadge environment={cfg.mock ? "local" : cfg.active_environment} />
      </Row>
      {environments.length > 0 && (
        <Row label={t("mcp.abpm.environments")}>
          <ul className="space-y-1">
            {environments.map((e) => (
              <li key={e}>
                <span className="font-medium">{t(`svc.environment.${e}`)}</span>
                {": "}
                {[cfg.environments[e].base_url, cfg.environments[e].credential_id && credential(cfg.environments[e].credential_id)].filter(Boolean).join(", ")}
                {cfg.environments[e].enabled === false && ` (${t("svc.environment.off_tag")})`}
              </li>
            ))}
          </ul>
        </Row>
      )}
      {headers.length > 0 && <Row label={t("svc.headers")}>{headers.join(", ")}</Row>}
      <Row label={t("svc.timeout")}>{service.timeout_seconds}</Row>
    </dl>
  );
}

interface Usage {
  used_by_agents: { id: string; name: string }[];
  used_by_skills: { id: string; name: string }[];
  used_by_knowledge: { id: string; name: string }[];
}

interface Detail {
  catalog: Catalog;
  tools: CatalogTool[];
  service: ServiceItem | null;
  credentials: Credential[];
  usage: Usage;
}

/** Podgląd zestawu (`/config/mcp/abpm/:toolsetId`): nazwa, konfiguracja usługi, narzędzia, użycie i informacje. */
export function AbpmToolsetPage() {
  const t = useT();
  const { toolsetId = "" } = useParams();
  const [detail, setDetail] = useState<Detail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const builtin = isBuiltin(toolsetId) ? toolsetId : null;

  useEffect(() => {
    let off = false;
    setDetail(null);
    setError(null);
    const load = async (): Promise<Detail> => {
      const [catalog, service, credentials, usage] = await Promise.all([
        api<Catalog>(builtin ? "/mcp/tools" : `/mcp/tools?service_id=${toolsetId}`),
        builtin ? null : api<ServiceItem>(`/services/${toolsetId}`),
        builtin ? [] : api<Paged<Credential>>("/credentials?limit=100").then((r) => r.items, () => []),
        api<Usage>(`/agents/toolsets/${toolsetId}/usage`).catch(() => ({ used_by_agents: [], used_by_skills: [], used_by_knowledge: [] })),
      ]);
      return { catalog, service, credentials, usage, tools: catalog.items.filter((x) => x.service_id === toolsetId) };
    };
    load().then(
      (d) => !off && setDetail(d),
      (e: unknown) => !off && setError(e instanceof ApiError && e.status === 404 ? t("mcp.abpm.not_found") : humanMessage(e)),
    );
    return () => {
      off = true;
    };
  }, [toolsetId, builtin, t]);

  const service = detail?.service ?? null;
  const name = builtin ? t(BUILTIN[builtin].title) : (service?.name ?? "");
  const tools: ToolRow[] = !detail
    ? []
    : builtin
      ? detail.catalog.builtins.filter((b) => builtinSet(b) === builtin).map((b) => ({ name: b.name, description: b.description, read_only: b.read_only }))
      : detail.tools.map((x) => ({
          name: x.name,
          title: x.title,
          description: x.description,
          read_only: x.read_only,
          to: `/config/services/${toolsetId}/operations/${x.operation}`,
          variant: x.environment ? x.service_name : undefined,
        }));
  const usedBy = detail
    ? [
        ...detail.usage.used_by_skills.map((k) => ({ id: `skill-${k.id}`, kind: t("related.kind.skill"), name: k.name, to: `/config/skills/${k.id}` })),
        ...detail.usage.used_by_agents.map((a) => ({ id: a.id, kind: t("related.kind.agent"), name: a.name, to: `/agents/${a.id}` })),
        ...detail.usage.used_by_knowledge.map((k) => ({ id: `knowledge-${k.id}`, kind: t("nav.knowledge"), name: k.name, to: `/config/knowledge/${k.id}` })),
      ]
    : [];

  return (
    <Page
      title={name || t("mcp.abpm_tools")}
      crumbs={[
        { label: t("nav.mcp"), to: "/config/mcp" },
        { label: t("mcp.abpm_tools"), to: ABPM_TOOLS },
      ]}
      actions={
        service && (
          <LinkButton to={`/config/services/${service.id}`}>
            <ArrowUpRight size={14} aria-hidden />
            {t("mcp.open_service")}
          </LinkButton>
        )
      }
    >
      {error && <Alert>{error}</Alert>}
      <ProgressIndicator active={!detail && !error} />
      {detail && (
        <>
          <Card title={t("mcp.section.basics")} collapseKey="mcp.abpm.basics">
            <dl className={DL}>
              <Row label={t("mcp.name")}>{name}</Row>
            </dl>
          </Card>
          {service && (
            <Card title={t("mcp.section.config")} collapseKey="mcp.abpm.config">
              <ServiceConfig service={service} credentials={detail.credentials} />
            </Card>
          )}
          <Card title={`${t("mcp.abpm.tools")} (${tools.length})`} icon={Wrench} collapseKey="mcp.abpm.tools">
            {tools.length > 0 ? (
              <ReadOnlyTools tools={tools} />
            ) : (
              <p className="text-sm text-muted">
                {t("mcp.abpm.no_ops")}{" "}
                {service && (
                  <Link to={`/config/services/${service.id}`} className="link">
                    {t("svc.operations")}
                  </Link>
                )}
              </p>
            )}
          </Card>
          <RelatedList label={t("library.used_by_names")} items={usedBy} empty={builtin === "builtin" ? t("mcp.abpm.builtin_used") : t("mcp.abpm.unused")} />
          {service && <AuditCard audit={service} />}
        </>
      )}
    </Page>
  );
}
