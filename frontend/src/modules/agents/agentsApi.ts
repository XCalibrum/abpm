// SPDX-License-Identifier: LicenseRef-ABPM
import type { PickerSource } from "@/modules/design_system";
import type { KnowledgeConfig } from "@/modules/sources";
import type { AuditInfo } from "@/modules/design_system";
/** Źródło okna wyboru agenta (szukanie i strony na serwerze). `exclude`: id, których nie ma na liście. */
export const agentSource = (exclude: string[] = []): PickerSource<{ id: string; name: string; role?: string; description?: string; folder_id?: string | null }> => ({
  path: exclude.length ? `/agents?exclude=${exclude.map(encodeURIComponent).join(",")}` : "/agents",
  folderScope: "agents",
  toItem: (a) => ({ id: a.id, label: a.name, detail: a.role, title: a.description, folder_id: a.folder_id }),
});

export const COLORS = ["blue", "teal", "green", "amber", "orange", "red", "pink", "violet"] as const;
export type AvatarColor = (typeof COLORS)[number];
export const MODELS = ["sonnet", "opus", "haiku"] as const;
export type ModelAlias = (typeof MODELS)[number];
export const EFFORTS = ["low", "medium", "high", "xhigh", "max"] as const;
export type Effort = (typeof EFFORTS)[number];
export const isAlias = (m: string | null | undefined): m is ModelAlias => MODELS.includes(m as ModelAlias);
export const BUILTIN_GROUPS = ["files_read", "files_write", "shell", "web", "mail", "graphics", "library", "view", "system"] as const;
export type BuiltinGroup = (typeof BUILTIN_GROUPS)[number];
/** grupa narzędzi wbudowanych albo komenda lokalna z listy administratora (`cmd:<id>`) */
export type BuiltinEntry = BuiltinGroup | `cmd:${string}`;
export const COMMAND_PREFIX = "cmd:";
/** nazwa pozycji narzędzi wbudowanych dla człowieka: grupy są tłumaczone, komenda pokazuje swój identyfikator */
export const builtinLabel = (t: (key: string) => string, key: string): string => (key.startsWith(COMMAND_PREFIX) ? key.slice(COMMAND_PREFIX.length) : t(`agent.builtin.${key}`));
/** Zakresy „Budowniczego XBPM” (agent tworzy zasoby z uprawnieniami człowieka) → uprawnienie potrzebne do włączenia. */
export const BUILDER_SCOPES = { processes: "process.manage", agents: "agent.manage", skills: "skill.manage", knowledge: "skill.manage", services: "service.manage", mcp: "mcp.manage", triggers: "trigger.manage", pages: "object.manage", objects: "object.manage", guides: "guide.manage", packages: "agent.manage" } as const;
export type BuilderScope = keyof typeof BUILDER_SCOPES;
/** Zakresy, których komplet włącza tryb przewodnika (guides i packages są dodatkowe). */
const EXTRA_SCOPES: BuilderScope[] = ["guides", "packages"];
export const isGuideMode = (scopes: string[]): boolean => (Object.keys(BUILDER_SCOPES) as BuilderScope[]).filter((s) => !EXTRA_SCOPES.includes(s)).every((s) => scopes.includes(s));
export type RuleKind = "focus" | "principle" | "on_error";
export type KnowledgeKind = "dir" | "url" | "repo" | "text" | "files";

export interface ToolRef {
  service_id: string;
  operation: string;
  /** środowisko usługi, brak = domyślne */
  environment?: string;
}

/** Odwołanie zapisywane w skillu i w zakresie kroku (bez pustego środowiska). */
export const refOf = ({ service_id, operation, environment }: ToolRef): ToolRef => ({ service_id, operation, ...(environment ? { environment } : {}) });

export interface McpRef {
  server_id: string;
  tools: string[] | null;
}

/** Skill z biblioteki — definiowany raz, wybierany w agentach. */
export interface SkillInput {
  name: string;
  instructions: string;
  tools: ToolRef[];
  mcp_servers: string[];
  /** zawężenie serwera MCP do wybranych narzędzi: `{id serwera: [nazwy]}`, brak wpisu = cały serwer */
  mcp_tool_filter?: Record<string, string[]>;
  /** źródła wiedzy wymagane przez skill — agent dostaje je razem ze skillem */
  knowledge: string[];
  /** narzędzia wbudowane wykonawcy, agent z tym skillem dostaje je automatycznie */
  builtin_tools?: BuiltinEntry[];
  /** zakresy Budowniczego XBPM, agent z tym skillem tworzy wskazane zasoby */
  builder?: BuilderScope[];
  /** „Dane z XBPM”: narzędzia objects_search i objects_get; objects puste = wszystkie obiekty */
  abpm_data?: { enabled: boolean; objects: string[] };
  output_template: string;
}

export interface LibrarySkill extends SkillInput, AuditInfo {
  id: string;
  visibility?: "private" | "public";
  folder_id?: string | null;
  resolved_tools: ResolvedTool[];
  resolved_knowledge?: { knowledge_id: string; title: string | null; kind: KnowledgeKind | null; missing: boolean }[];
  resolved_mcp_servers: { server_id: string; name: string | null; missing: boolean }[];
  used_by: string[];
  used_by_agents: { id: string; name: string; via?: "direct" | "skill" }[];
  used_by_skills?: { id: string; name: string }[];
  updated_at: string;
}

/** Źródło wiedzy z biblioteki. */
export interface KnowledgeInput {
  kind: KnowledgeKind;
  title: string;
  value: string;
  credential_id?: string | null;
  /** ustawienia indeksu, pominięte przy zapisie = bez zmian */
  config?: KnowledgeConfig;
}

export interface LibraryKnowledge extends KnowledgeInput, AuditInfo {
  id: string;
  visibility?: "private" | "public";
  folder_id?: string | null;
  used_by: string[];
  used_by_agents: { id: string; name: string; via?: "direct" | "skill" }[];
  used_by_skills?: { id: string; name: string }[];
  updated_at: string;
}

/** Sub-agent, któremu agent może zlecać zadania; `hint` mówi, kiedy to robić. */
export interface SubAgentRef {
  agent_id: string;
  hint: string;
}

export interface AgentSpec {
  name: string;
  role: string;
  description: string;
  /** główne zadanie — co agent robi w każdym procesie */
  goal?: string;
  avatar: { color: AvatarColor; variant: number };
  runtime: "claude-cli" | "copilot-cli" | "cursor-cli" | "openai-compatible";
  /** alias Claude (sonnet/opus/haiku) albo nazwa modelu z API zgodnego z OpenAI */
  model: string | null;
  /** poziom wysiłku modelu; null = domyślny CLI (nie dotyczy wykonawcy API zgodnego z OpenAI) */
  effort?: Effort | null;
  /** identyfikatory skilli z biblioteki */
  skills: string[];
  rules: { kind: RuleKind; text: string }[];
  /** agenci, którym ten agent deleguje zadania (do 10) */
  sub_agents?: SubAgentRef[];
  memory_mode: "remember" | "forget";
  anonymize: boolean;
  output_template: string;
  /** „Dostępny w aplikacji desktop”: rozmowa w aplikacji XBPM na pulpicie (gdy administrator włączył też funkcję) */
  desktop?: boolean;
  /** „Dostępny w aplikacji mobilnej”: rozmowa w aplikacji XBPM na telefonie */
  mobile?: boolean;
}

/** Pola, które child agent może nadpisać (reszta jest dziedziczona z parenta). */
export const OVERRIDABLE = ["role", "description", "goal", "avatar", "model", "effort", "skills", "rules", "sub_agents", "memory_mode", "anonymize", "output_template", "desktop", "mobile"] as const;

export interface AgentSummary extends AuditInfo {
  id: string;
  owner_id?: string;
  visibility?: "private" | "public";
  folder_id?: string | null;
  tags?: string[];
  /** child agent: rodzic, od którego dziedziczy konfigurację */
  parent_id: string | null;
  children_count: number;
  descendants_count: number;
  /** composite = ma co najmniej jedno dziecko; singleton (liść) — nie ma */
  composite: boolean;
  name: string;
  role: string;
  /** opis agenta — podpowiedź po najechaniu na wybór agenta (np. w edytorze procesu) */
  description?: string;
  avatar: { color: AvatarColor; variant: number };
  model: string | null;
  /** wykonawca agenta (od niego zależy wygląd ośmiornicy) */
  runtime?: AgentSpec["runtime"];
  effort?: Effort | null;
  skill_count: number;
  knowledge_count: number;
  tool_count: number;
  memory_mode: "remember" | "forget";
  /** agenci, którzy mają tego agenta jako sub-agenta (ikonka „używany jako sub-agent”) */
  used_by_agents?: { id: string; name: string }[];
  sub_agent_count?: number;
  version: number;
  updated_at: string;
}

/** Uprawnienie, które agent dostaje ze skilli: klucz i nazwy skilli, które je dają. */
export interface Granted<K extends string = string> {
  key: K;
  via: string[];
}

export interface ResolvedTool extends ToolRef {
  name: string | null;
  title: string;
  service_name: string | null;
  read_only: boolean;
  missing: boolean;
}

/** Wiedza agenta: wybrana wprost albo wymagana przez skille (wtedy zablokowana do odznaczenia). */
export interface EffectiveKnowledge {
  knowledge_id: string;
  title: string | null;
  kind: KnowledgeKind | null;
  required_by: string[];
  missing: boolean;
}

export interface AgentDetail extends AgentSummary {
  spec: AgentSpec;
  effective_knowledge?: EffectiveKnowledge[];
  parent_name: string | null;
  /** tylko pola zmienione przez childa */
  overrides: Partial<AgentSpec>;
  overridden_fields: (keyof AgentSpec)[];
  inherited_fields: (keyof AgentSpec)[];
  /** narzędzia usług, które agent dostaje ze skilli (`via` = nazwy skilli) */
  effective_tools?: (ResolvedTool & { via: string[] })[];
  /** serwery MCP z jego skilli (`tools` = zawężenie, null = cały serwer) */
  effective_mcp?: { server_id: string; name: string | null; tools: string[] | null; missing: boolean; via: string[] }[];
  /** narzędzia wbudowane ze skilli agenta (`via` = nazwy skilli) */
  effective_builtin?: Granted<BuiltinEntry>[];
  /** zakresy Budowania w XBPM ze skilli agenta */
  effective_builder?: Granted<BuilderScope>[];
  resolved_sub_agents?: { agent_id: string; name: string | null; role: string; hint: string; missing: boolean }[];
  resolved_skills: { id: string; name: string | null; missing: boolean }[];
}

export const sameRef = (a: ToolRef, b: ToolRef) => a.service_id === b.service_id && a.operation === b.operation && (a.environment ?? "") === (b.environment ?? "");

/** Zasady jednego rodzaju jako lista punktów do edytora (podpunkty zostają w treści zasady). */
export const rulesToMarkdown = (texts: string[]) => texts.map((t) => `- ${t}`).join("\n");

const ITEM = /^([-*+]|\d+[.)])\s+(.*)$/;

/**
 * Tekst z edytora → zasady: każdy punkt najwyższego poziomu (albo akapit) to jedna zasada,
 * wcięte linie (podpunkty) dopisują się do niej. Puste linie pomijane.
 */
export function markdownToRules(md: string): string[] {
  const rules: string[] = [];
  for (const raw of md.replace(/\r\n/g, "\n").split("\n")) {
    if (!raw.trim()) continue;
    const indented = /^\s/.test(raw);
    if (indented && rules.length) {
      rules[rules.length - 1] += `\n${raw.trimEnd()}`;
      continue;
    }
    const line = raw.trim().replace(/^#+\s*/, "");
    rules.push((line.match(ITEM)?.[2] ?? line).trim());
  }
  return rules.filter(Boolean);
}
