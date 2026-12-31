// SPDX-License-Identifier: LicenseRef-ABPM
import { choiceField, flagField, textField, useAssistantForm } from "@/shared/assistantForm";
import { BookOpen, Check, FileText, GitBranch, IdCard, SlidersHorizontal, ListChecks, MessageSquare, Network, Plus, Sparkles, Target, Terminal, Trash2, Undo2, Unlink, Wrench } from "lucide-react";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Alert, AuditCard, Button, Card, CardGrid, ConfirmDialog, ExportLink, InfoTip, LinkButton, ModelField, Page, RelatedList, RichTextField, Segmented, Switch, TextField, PickerDialog, PickerField, ToggleList, useProbe, type PickerSource, type RelatedItem, IconField } from "@/modules/design_system";
import type { McpServerItem } from "@/modules/services/McpPage";
import { AdvancedOnly, useCurrentUser } from "@/modules/shell";
import { SubAgentPicker } from "./SubAgentPicker";
import { PresenceMark, SyncNotice, typingNow, useVersioned } from "@/modules/presence";
import { api, ApiError, humanMessage } from "@/shared/api";
import { cn } from "@/shared/cn";
import { useLocalized } from "@/shared/fieldTranslations";
import { useT } from "@/shared/i18n";
import { AgentAvatar, AVATAR_HEX } from "./AgentAvatar";
import { builtinLabel, COLORS, EFFORTS, isAlias, isGuideMode, markdownToRules, MODELS, rulesToMarkdown, type AgentDetail, type AgentSpec, type AgentSummary, type Granted, type LibrarySkill, type McpRef, type Effort, type ModelAlias, type RuleKind } from "./agentsApi";
import { HistoryCard } from "@/modules/memory/HistoryCard";
import { MemoryCard } from "@/modules/memory/MemoryCard";
import { Octopus } from "./Octopus";
import { lookOf, useOctopusLooks } from "./octopusLook";
import { SubAgentFleet } from "./SubAgentFleet";
import { readOctopusVariant, useAgentActivity, useAgentDirs } from "./useAgentActivity";

const RULE_KINDS: RuleKind[] = ["focus", "principle", "on_error"];

/** Agent + dane do wyboru (biblioteka, katalog narzędzi, serwery MCP, domyślny model) + zapis. */
function useAgent(agentId: string) {
  const [agent, setAgent] = useState<AgentDetail | null>(null);
  const [skills, setSkills] = useState<LibrarySkill[]>([]);
  const [defaults, setDefaults] = useState<RuntimeDefaults>(NO_DEFAULTS);
  const [error, setError] = useState<string | null>(null);
  const [saveErrors, setSaveErrors] = useState<string[]>([]);
  const latest = useRef<AgentSpec | null>(null);

  // tylko wybrane skille (biblioteka może być duża): potrzebne do narzędzi i wiedzy wymaganych przez skille
  const skillIds = (agent?.spec.skills ?? []).join(",");
  useEffect(() => {
    if (!skillIds) return setSkills([]);
    api<{ items: LibrarySkill[] }>(`/skills?ids=${skillIds}&limit=200`).then((r) => setSkills(r.items), () => setSkills([]));
  }, [skillIds]);

  /** pola zmienione na ekranie, których serwer jeszcze nie przyjął (do „Zapisz mimo to”) */
  const pending = useRef<Partial<AgentSpec>>({});
  const current = useRef<AgentDetail | null>(null);
  current.current = agent;
  const show = useCallback((fresh: AgentDetail) => {
    pending.current = {};
    latest.current = fresh.spec;
    current.current = fresh;
    setAgent(fresh);
    setSaveErrors([]);
  }, []);
  const version = useVersioned<AgentDetail>({
    kind: "agent",
    id: agentId,
    load: () => api<AgentDetail>(`/agents/${agentId}`),
    adopt: show,
    dirty: () => Object.keys(pending.current).length > 0 || typingNow(),
    same: (fresh) => setAgent((a) => (a ? { ...fresh, spec: a.spec, name: a.name } : fresh)),
    onError: (message) => setSaveErrors([message]),
  });
  const { seen, write, rebase } = version;
  /** stan z serwera po wczytaniu albo po zmianie zrobionej z tego ekranu (np. odpięcie od nadrzędnego) */
  const replace = useCallback(
    (fresh: AgentDetail) => {
      seen(fresh);
      show(fresh);
    },
    [seen, show],
  );

  useEffect(() => {
    api<AgentDetail>(`/agents/${agentId}`).then(replace, (e: unknown) => setError(humanMessage(e)));
    api<{ items: { key: string; value: unknown }[] }>("/settings").then(
      (r) => {
        const v = (key: string, fallback = "") => String(r.items.find((i) => i.key === key)?.value ?? fallback);
        setDefaults({ "claude-cli": v("agents.default_model", "sonnet"), "copilot-cli": v("runtime.copilot_default_model"), "cursor-cli": v("runtime.cursor_default_model"), "openai-compatible": v("runtime.openai_default_model") });
      },
      () => undefined,
    );
  }, [agentId, replace]);

  const save = useCallback(
    (spec: AgentSpec) => {
      const shown = current.current?.spec;
      for (const key of Object.keys(spec) as (keyof AgentSpec)[]) {
        if (!shown || JSON.stringify(shown[key]) !== JSON.stringify(spec[key])) pending.current = { ...pending.current, [key]: spec[key] };
      }
      latest.current = spec;
      if (current.current) current.current = { ...current.current, spec, name: spec.name };
      setAgent((a) => (a ? { ...a, spec, name: spec.name } : a));
      write((query) => api<AgentDetail>(`/agents/${agentId}${query}`, { method: "PUT", body: spec })).then(
        (saved) => {
          if (!saved) return;
          if (latest.current === spec) pending.current = {};
          // późniejsza zmiana czeka w kolejce — nie cofaj jej odpowiedzią na wcześniejszą
          setAgent(latest.current === spec ? saved : { ...saved, spec: latest.current ?? saved.spec });
          setSaveErrors([]);
        },
        (e: unknown) => setSaveErrors(e instanceof ApiError && e.issues.length ? [e.message, ...e.issues.map((i) => i.message)] : [humanMessage(e)]),
      );
    },
    [agentId, write],
  );
  /** „Zapisz mimo to”: na najnowszą wersję nakładamy tylko to, co zmieniono na tym ekranie */
  const overwrite = useCallback(async () => {
    const changes = pending.current;
    const fresh = await rebase();
    if (!fresh) return;
    show(fresh);
    save({ ...fresh.spec, ...changes });
  }, [rebase, show, save]);
  const sync = { conflict: version.conflict, stale: version.stale, load: () => void version.reload(), overwrite: () => void overwrite() };
  return { agent, skills, defaults, error, saveErrors, save, replace, sync };
}

function ColorPicker({ value, onChange }: { value: AgentSpec["avatar"]; onChange: (v: AgentSpec["avatar"]) => void }) {
  const t = useT();
  return (
    <div className="flex flex-col gap-1">
      <span className="text-sm text-muted">{t("agent.avatar.color")}</span>
      <div role="radiogroup" aria-label={t("agent.avatar.color")} className="flex flex-wrap gap-2">
        {COLORS.map((c) => (
          <button
            key={c}
            type="button"
            role="radio"
            aria-checked={value.color === c}
            aria-label={t(`agent.color.${c}`)}
            onClick={() => onChange({ ...value, color: c })}
            className={cn("grid h-7 w-7 place-items-center rounded-full ring-offset-2 ring-offset-surface", value.color === c && "ring-2 ring-accent")}
            style={{ backgroundColor: AVATAR_HEX[c] }}
          >
            {value.color === c && <Check size={14} color="#fff" aria-hidden />}
          </button>
        ))}
      </div>
    </div>
  );
}

/** Widoczna etykieta nad kontrolką, która ma własną nazwę dostępną (jak etykiety pól tekstowych). */
function Labeled({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex flex-col items-start gap-1">
      <span aria-hidden className="text-sm text-muted">
        {label}
      </span>
      {children}
    </div>
  );
}

type RuntimeDefaults = Record<AgentSpec["runtime"], string>;
const NO_DEFAULTS: RuntimeDefaults = { "claude-cli": "sonnet", "copilot-cli": "", "cursor-cli": "", "openai-compatible": "" };

function DetailsCard({ agent, defaults, save }: { agent: AgentDetail; defaults: RuntimeDefaults; save: (s: AgentSpec) => void }) {
  const activity = useAgentActivity(agent.id);
  const variant = readOctopusVariant();
  const look = lookOf(useOctopusLooks(), agent.spec.runtime);
  const t = useT();
  const s = agent.spec;
  const defaultModel = defaults["claude-cli"];
  const fallback = defaults[s.runtime];
  const defaultLabel = t("agent.model.default", { model: s.runtime === "claude-cli" && fallback ? t(`model.${fallback}`) : fallback || t("model.none") });
  const set = (patch: Partial<AgentSpec>) => save({ ...s, ...patch });
  return (
    <>
      <Card title={t("agent.section.basics")} icon={IdCard} collapseKey="agent.details" className="lg:col-span-2">
        <div className="flex gap-6">
          <div className="grid min-w-0 flex-1 content-start gap-4 sm:grid-cols-2">
            <TextField label={t("agent.name")} value={s.name} translateRef={`agent:${agent.id}:name`} onCommit={(name) => set({ name: name.trim() })} />
            <TextField label={t("agent.role")} value={s.role} placeholder={t("agent.role_placeholder")} onCommit={(role) => set({ role })} />
            <div className="sm:col-span-2">
              <RichTextField label={t("agent.description")} value={s.description} translateRef={`agent:${agent.id}:description`} minRows={2} onCommit={(description) => set({ description })} />
            </div>
            <ColorPicker value={s.avatar} onChange={(avatar) => set({ avatar })} />
            <IconField className="sm:col-span-2" owner={{ kind: "agent", id: agent.id }} fallback={<AgentAvatar name={s.name} color={s.avatar.color} size={60} />} />
          </div>
          <div className="hidden shrink-0 flex-col items-center gap-1 self-center md:flex">
          <Octopus
            load={activity ? Math.min(1, (activity.running + activity.queued) / activity.limit) : undefined}
            tasks={activity ? activity.running + activity.queued : 0}
            variant={variant}
            color={s.avatar.color}
            skills={s.skills.length}
            tools={agent.tool_count}
            knowledge={agent.effective_knowledge?.length ?? 0}
            model={isAlias(s.model) ? s.model : s.runtime === "openai-compatible" ? "sonnet" : (MODELS.includes(defaultModel as ModelAlias) ? (defaultModel as ModelAlias) : "sonnet")}
            memory={s.memory_mode}
            anonymize={s.anonymize}
            accessory={look.accessory}
            eyes={look.eyes}
            className="w-44 opacity-90"
          />
          <SubAgentFleet agent={agent} />
          {activity && <p className="text-xs text-muted" aria-live="polite">{t("agent.activity", { running: activity.running, queued: activity.queued, day: activity.last_day })}</p>}
          </div>
        </div>
      </Card>
      <Card title={t("agent.section.config")} icon={SlidersHorizontal} collapseKey="agent.config" className="lg:col-span-2">
        {/* wykonawca, model i wysiłek zawsze razem w jednej kolumnie */}
        <div className="grid gap-4 sm:grid-cols-2">
          <div className="flex min-w-0 flex-col gap-4">
            {!agent.parent_id && (
              <Labeled label={t("agent.runtime.label")}>
                <Segmented<AgentSpec["runtime"]>
                  label={t("agent.runtime.label")}
                  value={s.runtime}
                  onChange={(runtime) => set({ runtime, model: null })}
                  options={(["claude-cli", "copilot-cli", "cursor-cli", "openai-compatible"] as const).map((r) => ({ value: r, label: t(`agent.runtime.${r}`) }))}
                />
              </Labeled>
            )}
            <div className="space-y-2">
              <ModelField label={t("agent.model")} runtime={s.runtime} value={s.model} defaultLabel={defaultLabel} onChange={(model) => set({ model })} />
              {s.runtime === "copilot-cli" && <p className="text-xs text-warning">{t("agent.runtime.note.copilot-cli")}</p>}
              {s.runtime === "cursor-cli" && <p className="text-xs text-warning">{t("agent.runtime.note.cursor-cli")}</p>}
            </div>
            <Labeled label={t("agent.effort")}>
              <Segmented<Effort | "default">
                label={t("agent.effort")}
                value={s.effort ?? "default"}
                onChange={(v) => set({ effort: v === "default" ? null : v })}
                options={[{ value: "default", label: t("agent.effort.default") }, ...EFFORTS.map((e) => ({ value: e, label: t(`agent.effort.${e}`) }))]}
              />
            </Labeled>
          </div>
          <div className="flex min-w-0 flex-col gap-4">
            <Labeled label={t("agent.memory")}>
              <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
                <Segmented<AgentSpec["memory_mode"]>
                  label={t("agent.memory")}
                  value={s.memory_mode}
                  onChange={(memory_mode) => set({ memory_mode })}
                  options={[
                    { value: "remember", label: t("agent.memory.remember") },
                    { value: "forget", label: t("agent.memory.forget") },
                  ]}
                />
                <Switch checked={s.anonymize} onChange={(anonymize) => set({ anonymize })} label={t("agent.memory.anonymize")} />
              </div>
            </Labeled>
            <span className="flex items-center gap-1">
              <Switch checked={s.desktop === true} onChange={(desktop) => set({ desktop })} label={t("agent.desktop")} />
              <InfoTip text={t("agent.desktop.info")} label={t("agent.desktop")} />
            </span>
            <span className="flex items-center gap-1">
              <Switch checked={s.mobile === true} onChange={(mobile) => set({ mobile })} label={t("agent.mobile")} />
              <InfoTip text={t("agent.mobile.info")} label={t("agent.mobile")} />
            </span>
          </div>
        </div>
      </Card>
    </>
  );
}

const SKILL_SOURCE: PickerSource<LibrarySkill> = { path: "/skills", folderScope: "skills", toItem: (k) => ({ id: k.id, label: k.name, detail: k.instructions.split("\n")[0], folder_id: k.folder_id, to: `/config/skills/${k.id}` }) };

function SkillsCard({ spec, save }: { spec: AgentSpec; save: (s: AgentSpec) => void }) {
  const t = useT();
  return (
    <Card
      title={t("agent.block.skills")}
      collapseKey="agent.skills"
      icon={Sparkles}
      actions={
        <LinkButton to="/config/skills/new" variant="ghost" aria-label={t("skill.new")}>
          <Plus size={14} aria-hidden />
        </LinkButton>
      }
    >
      <PickerField
        label={t("agent.block.skills")}
        source={SKILL_SOURCE}
        value={spec.skills}
        onChange={(skills) => save({ ...spec, skills })}
        empty={<EmptyLibrary text={t("empty.skills")} to="/config/skills/new" label={t("skill.new")} />}
        addLabel={t("picker.add")}
      />
    </Card>
  );
}

const MAX_SUB_AGENTS = 10;

/** Ustawienia sub-agenta w skrócie: tło dla AI, która proponuje, kiedy mu zlecać zadania. */
async function subAgentContext(id: string, t: (key: string) => string): Promise<string> {
  const d = await api<AgentDetail>(`/agents/${id}`);
  const s = d.spec;
  const part = (title: string, body: string | undefined) => (body?.trim() ? [`## ${title}`, body.trim().slice(0, 3000)] : []);
  const rules = (kind: RuleKind) => rulesToMarkdown(s.rules.filter((r) => r.kind === kind).map((r) => r.text));
  return [
    `# ${d.name}`,
    ...part(t("agent.role"), s.role),
    ...part(t("agent.description"), s.description),
    ...part(t("agent.goal"), s.goal),
    ...part(t("agent.block.skills"), d.resolved_skills.filter((k) => !k.missing).map((k) => `- ${k.name}`).join("\n")),
    ...part(t("agent.rules.focus"), rules("focus")),
    ...part(t("agent.rules.principle"), rules("principle")),
    ...part(t("agent.rules.on_error"), rules("on_error")),
    ...part(t("agent.output.template"), s.output_template),
  ].join("\n\n").slice(0, 11_000);
}

/** Sub-agenci: agenci, którym ten agent może zlecać zadania. Przy każdym wskazówka, kiedy to robić. */
function SubAgentsCard({ agent, spec, save }: { agent: AgentDetail; spec: AgentSpec; save: (s: AgentSpec) => void }) {
  const t = useT();
  const refs = spec.sub_agents ?? [];
  const names = new Map((agent.resolved_sub_agents ?? []).map((r) => [r.agent_id, r]));
  const setIds = (ids: string[]) => save({ ...spec, sub_agents: ids.slice(0, MAX_SUB_AGENTS).map((id) => refs.find((r) => r.agent_id === id) ?? { agent_id: id, hint: "" }) });
  const shownName = useLocalized(`agent:${agent.id}:name`, agent.name);
  const setHint = (id: string, hint: string) => save({ ...spec, sub_agents: refs.map((r) => (r.agent_id === id ? { ...r, hint } : r)) });
  return (
    <Card
      title={t("agent.block.sub_agents")}
      collapseKey="agent.sub_agents"
      icon={Network}
      actions={
        <LinkButton to="/agents/new" variant="ghost" aria-label={t("agent.new")}>
          <Plus size={14} aria-hidden />
        </LinkButton>
      }
    >
      <SubAgentPicker selfId={agent.id} crumbs={[t("nav.agents"), shownName]} value={refs.map((r) => r.agent_id)} max={MAX_SUB_AGENTS} onChange={setIds} />
      {refs.length >= MAX_SUB_AGENTS && <p className="text-xs text-muted">{t("agent.sub_agents.limit")}</p>}
      {refs.length > 0 && (
        <ul aria-label={t("agent.block.sub_agents")} className="space-y-3">
          {refs.map((r) => {
            const info = names.get(r.agent_id);
            return (
              <li key={r.agent_id} className="space-y-1">
                <p className="text-sm font-medium">
                  {info?.missing ? (
                    t("agent.sub_agents.missing")
                  ) : (
                    <Link to={`/agents/${r.agent_id}`} className="link">
                      {info?.name ?? r.agent_id}
                    </Link>
                  )}
                  {info?.role && <span className="ml-2 text-xs font-normal text-muted">{info.role}</span>}
                </p>
                <RichTextField
                  label={t("agent.sub_agents.hint")}
                  value={r.hint}
                  placeholder={t("agent.sub_agents.hint_placeholder")}
                  minRows={3}
                  onCommit={(hint) => setHint(r.agent_id, hint.trim())}
                  suggestion={info?.missing ? undefined : { label: t("agent.sub_agents.suggest"), instruction: t("agent.sub_agents.suggest_instruction", { parent: agent.name }), getContext: () => subAgentContext(r.agent_id, t) }}
                />
              </li>
            );
          })}
        </ul>
      )}
    </Card>
  );
}

/** Wiedza agenta pochodzi ze skilli: tu tylko podgląd z informacją, który skill ją daje. */
function KnowledgeCard({ agent }: { agent: AgentDetail }) {
  const t = useT();
  const items = agent.effective_knowledge ?? [];
  if (items.length === 0) return null;
  return (
    <Card title={t("agent.block.knowledge")} collapseKey="agent.knowledge" icon={BookOpen} className="lg:col-span-2">
      <ul aria-label={t("agent.block.knowledge")} className="divide-y divide-border">
          {items.map((k) => (
            <li key={k.knowledge_id} className="flex items-center gap-2 py-1.5 text-sm">
              {k.missing ? (
                <span className="min-w-0 flex-1 break-words">{t("agent.knowledge.missing")}</span>
              ) : (
                <Link to={`/config/knowledge/${k.knowledge_id}`} className="min-w-0 flex-1 break-words link">
                  {k.title ?? k.knowledge_id}
                </Link>
              )}
              {k.kind && <Badge tone="muted">{t(`agent.knowledge.${k.kind}`)}</Badge>}
              <span className="shrink-0 text-xs text-muted">{t("agent.from_skill", { name: k.required_by.join(", ") })}</span>
            </li>
          ))}
      </ul>
    </Card>
  );
}

export function EmptyLibrary({ text, to, label }: { text: string; to: string; label: string }) {
  return (
    <p className="text-sm text-muted">
      {text}{" "}
      <Link to={to} className="link">
        {label}
      </Link>
    </p>
  );
}

function Badge({ children, tone }: { children: string; tone: "success" | "warning" | "muted" }) {
  const cls = { success: "bg-success/10 text-success", warning: "bg-warning/10 text-warning", muted: "bg-raised text-muted" }[tone];
  return <span className={cn("shrink-0 rounded px-1.5 py-0.5 text-[10px]", cls)}>{children}</span>;
}

/** Podsekcja karty narzędzi: nagłówek z licznikiem wybranych, a gdy pusto — odnośnik do dodania. */
function ToolSection({ title, chosen, total, empty, addTo, addLabel, children }: { title: string; chosen?: number; total?: number; empty?: string; addTo?: string; addLabel?: string; children?: ReactNode }) {
  return (
    <section aria-label={title} className="space-y-1">
      <h3 className="flex items-center gap-2 text-xs font-medium text-muted">
        <span className="flex-1">{title}</span>
        {total !== undefined && total > 0 && (
          <span aria-hidden className="tabular-nums">
            {chosen}/{total}
          </span>
        )}
      </h3>
      {empty && addTo && addLabel ? <EmptyLibrary text={empty} to={addTo} label={addLabel} /> : children}
    </section>
  );
}

/** Serwer MCP: przełącznik całego serwera, a gdy włączony — zawężenie do wybranych narzędzi. */
function McpServerToggle({ server, value, onChange, lockedBy }: { server: McpServerItem; value: McpRef | undefined; onChange: (next: McpRef | null) => void; lockedBy?: string }) {
  const t = useT();
  const locked = !!lockedBy;
  const names = server.tools.map((x) => x.name);
  const picked = locked ? names : value ? (value.tools ?? names) : [];
  const detail = lockedBy
    ? t("agent.tools.skill_required", { name: lockedBy })
    : !value
      ? t("mcp.tool_count", { count: names.length })
      : value.tools === null
        ? t("agent.tools.mcp_all", { count: names.length })
        : t("agent.tools.mcp_some", { n: picked.length, count: names.length });
  const toggleTool = (name: string, on: boolean) => {
    if (locked) return;
    const next = on ? [...picked, name] : picked.filter((n) => n !== name);
    if (!next.length) onChange(null);
    else onChange({ server_id: server.id, tools: names.every((n) => next.includes(n)) ? null : names.filter((n) => next.includes(n)) });
  };
  return (
    <div>
      <ToggleList
        label={server.name}
        items={[{
          key: server.id,
          label: server.name,
          to: `/config/mcp/${server.id}`,
          detail,
          checked: locked || !!value,
          disabled: locked,
          badge: locked ? <Badge tone="muted">{t("agent.tools.required")}</Badge> : undefined,
        }]}
        onToggle={(_, on) => {
          if (!locked) onChange(on ? { server_id: server.id, tools: null } : null);
        }}
      />
      {(locked || value) && server.tools.length > 0 && (
        <div className="ml-4 border-l-2 border-accent/30 pl-3">
          <ToggleList
            label={t("agent.tools.mcp_narrow", { name: server.name })}
            items={server.tools.map((tool) => ({
              key: tool.name,
              label: tool.name,
              detail: tool.description.split("\n")[0] || undefined,
              checked: picked.includes(tool.name),
              disabled: locked,
              badge: tool.read_only ? <Badge tone="success">{t("svc.read_only")}</Badge> : <Badge tone="warning">{t("agent.tools.writes")}</Badge>,
            }))}
            onToggle={toggleTool}
          />
        </div>
      )}
    </div>
  );
}

const MCP_SOURCE: PickerSource<McpServerItem> = { path: "/mcp/servers", folderScope: "mcp", toItem: (m) => ({ id: m.id, label: m.name, folder_id: m.folder_id }) };

/** Serwery MCP agenta: do 10 — przełączniki w miejscu; więcej — wybrane serwery + okno z drzewem i szukaniem. */
export function McpServersPicker({ servers, required, setServer }: { servers: McpRef[]; required: Map<string, string[]>; setServer: (id: string, next: McpRef | null) => void }) {
  const t = useT();
  const { page, many } = useProbe(MCP_SOURCE, () => undefined);
  const ids = [...new Set([...servers.map((m) => m.server_id), ...required.keys()])];
  const [chosen, setChosen] = useState<McpServerItem[]>([]);
  const key = ids.join(",");
  useEffect(() => {
    if (!many || !key) return setChosen([]);
    api<{ items: McpServerItem[] }>(`/mcp/servers?ids=${key}&limit=200`).then((r) => setChosen(r.items), () => setChosen([]));
  }, [many, key]);
  const [open, setOpen] = useState(false);
  if (!page) return null;
  if (page.total === 0) return <EmptyLibrary text={t("agent.tools.mcp_empty")} to="/config/mcp/new" label={t("mcp.add")} />;
  const row = (srv: McpServerItem) => (
    <McpServerToggle key={srv.id} server={srv} value={required.has(srv.id) ? { server_id: srv.id, tools: null } : servers.find((m) => m.server_id === srv.id)} lockedBy={required.get(srv.id)?.join(", ")} onChange={(next) => setServer(srv.id, next)} />
  );
  if (!many) return <>{page.items.map(row)}</>;
  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs text-muted">{t("picker.chosen", { count: ids.length })}</span>
        <Button onClick={() => setOpen(true)}>
          <Plus size={14} aria-hidden />
          {t("picker.add")}
        </Button>
      </div>
      {chosen.map(row)}
      <PickerDialog
        open={open}
        onOpenChange={setOpen}
        title={t("mcp.external")}
        source={MCP_SOURCE}
        render={(rows) => (
          <ToggleList
            label={t("mcp.external")}
            items={rows.map((m) => ({ key: m.id, label: m.name, to: `/config/mcp/${m.id}`, detail: t("mcp.tool_count", { count: m.tools.length }), checked: ids.includes(m.id), disabled: required.has(m.id) }))}
            onToggle={(id, on) => setServer(id, on ? { server_id: id, tools: null } : null)}
          />
        )}
      />
    </div>
  );
}

/** Narzędzia, które agent dostaje ze skilli. Pokazuje tylko to, co agent faktycznie ma, a bez niczego nie renderuje się wcale. */
function ToolsCard({ agent, spec }: { agent: AgentDetail; spec: AgentSpec }) {
  const t = useT();
  const tools = agent.effective_tools ?? [];
  const mcp = agent.effective_mcp ?? [];
  /** OpenHands daje tylko pliki i polecenia systemowe, bez narzędzi Internetu */
  const builtin = (agent.effective_builtin ?? []).filter((g) => spec.runtime !== "openai-compatible" || g.key !== "web");
  const builder = agent.effective_builder ?? [];
  if (!tools.length && !mcp.length && !builtin.length && !builder.length) return null;
  return (
    <Card title={t("agent.block.tools")} collapseKey="agent.tools" icon={Wrench} className="lg:col-span-2">
      {tools.length > 0 && (
        <ToolSection title={t("agent.tools.services")} chosen={tools.length}>
          <ul aria-label={t("agent.tools.services")} className="divide-y divide-border">
            {tools.map((tool) => (
              <li key={`${tool.service_id}.${tool.operation}.${tool.environment ?? ""}`} className="flex items-center gap-2 py-1.5 text-sm">
                {tool.missing ? (
                  <span className="min-w-0 flex-1 truncate">{`${tool.service_id}.${tool.operation}`}</span>
                ) : (
                  <Link to={`/config/services/${tool.service_id}/operations/${tool.operation}`} className="min-w-0 flex-1 truncate link">
                    {tool.title}
                  </Link>
                )}
                {tool.environment && <Badge tone="warning">{t(`svc.environment.${tool.environment}`)}</Badge>}
                {tool.read_only ? <Badge tone="success">{t("svc.read_only")}</Badge> : <Badge tone="warning">{t("agent.tools.writes")}</Badge>}
                <span className="shrink-0 text-xs text-muted">{t("agent.from_skill", { name: tool.via.join(", ") })}</span>
              </li>
            ))}
          </ul>
        </ToolSection>
      )}
      {mcp.length > 0 && (
        <ToolSection title={t("mcp.external")}>
          <ul aria-label={t("mcp.external")} className="divide-y divide-border">
            {mcp.map((m) => (
              <li key={m.server_id} className="flex items-center gap-2 py-1.5 text-sm">
                {m.missing ? (
                  <span className="min-w-0 flex-1 truncate">{m.server_id}</span>
                ) : (
                  <Link to={`/config/mcp/${m.server_id}`} className="min-w-0 flex-1 truncate link">
                    {m.name ?? m.server_id}
                  </Link>
                )}
                <Badge tone="muted">{m.tools === null ? t("agent.tools.mcp_all_short") : t("agent.tools.mcp_some_short", { n: m.tools.length })}</Badge>
                <span className="shrink-0 text-xs text-muted">{t("agent.from_skill", { name: m.via.join(", ") })}</span>
              </li>
            ))}
          </ul>
        </ToolSection>
      )}
      {builtin.length > 0 && (
        <ToolSection title={t("agent.tools.builtin")}>
          <GrantedList label={t("agent.tools.builtin")} items={builtin} name={(g) => builtinLabel(t, g)} icon={<Terminal size={12} className="shrink-0 text-muted" aria-hidden />} />
        </ToolSection>
      )}
      {builder.length > 0 && (
        <ToolSection title={t("agent.tools.builder")}>
          <GrantedList label={t("agent.tools.builder")} items={builder} name={(s) => t(`agent.builder.${s}`)} icon={<Wrench size={12} className="shrink-0 text-muted" aria-hidden />} />
          {isGuideMode(builder.map((b) => b.key)) &&<p className="text-xs text-muted">{t("agent.builder.guide")}</p>}
        </ToolSection>
      )}
    </Card>
  );
}

/** Narzędzia wbudowane albo zakresy budowania, które agent dostaje ze swoich skilli (tylko podgląd). */
function GrantedList({ label, items, name, icon }: { label: string; items: Granted[]; name: (key: string) => string; icon: ReactNode }) {
  const t = useT();
  return (
    <ul aria-label={label} className="divide-y divide-border">
      {items.map((g) => (
        <li key={g.key} className="flex items-center gap-2 py-1.5 text-sm">
          {icon}
          <span className="min-w-0 flex-1 truncate">{name(g.key)}</span>
          <span className="shrink-0 text-xs text-muted">{t("agent.from_skill", { name: g.via.join(", ") })}</span>
        </li>
      ))}
    </ul>
  );
}

/** Kolor paska grupy zasad (te same barwy co poziomy struktury w edytorze). */
const RULE_TONE: Record<RuleKind, string> = { focus: "bg-[rgb(var(--lvl1))]", principle: "bg-[rgb(var(--lvl2))]", on_error: "bg-warning" };

/** Zasady w trzech grupach; każdy punkt listy to jedna zasada, podpunkty ją doprecyzowują. */
function RulesCard({ spec, save }: { spec: AgentSpec; save: (s: AgentSpec) => void }) {
  const t = useT();
  const texts = (kind: RuleKind) => spec.rules.filter((r) => r.kind === kind).map((r) => r.text);
  const commit = (kind: RuleKind, md: string) => {
    const of = (k: RuleKind) => (k === kind ? markdownToRules(md) : texts(k)).map((text) => ({ kind: k, text }));
    save({ ...spec, rules: RULE_KINDS.flatMap(of) });
  };
  return (
    <Card title={t("agent.block.rules")} icon={ListChecks} collapseKey="agent.rules">
      {RULE_KINDS.map((kind) => (
        <div key={kind} className="flex gap-2">
          <span aria-hidden className={cn("mt-1 w-1 shrink-0 rounded-full", RULE_TONE[kind])} />
          <RichTextField className="min-w-0 flex-1" label={t(`agent.rules.${kind}`)} value={rulesToMarkdown(texts(kind))} placeholder={t("agent.rules.placeholder")} minRows={3} onCommit={(md) => commit(kind, md)} />
        </div>
      ))}
    </Card>
  );
}

function PromptCard({ agentId, version }: { agentId: string; version: number }) {
  const t = useT();
  const [text, setText] = useState<string | null>(null);
  useEffect(() => {
    api<{ prompt: string }>(`/agents/${agentId}/prompt`).then((r) => setText(r.prompt), () => setText(null));
  }, [agentId, version]);
  return (
    <Card title={`${t("agent.prompt")} · ${t("agent.version", { version })}`} icon={FileText} collapseKey="agent.prompt" className="lg:col-span-2">
      <pre className="max-h-96 overflow-y-auto overflow-x-hidden whitespace-pre-wrap break-words font-mono text-xs">{text ?? "…"}</pre>
    </Card>
  );
}

/** Krótki opis wartości pola do porównania z parentem: skalar jako tekst, lista jako liczba elementów. */
function brief(value: unknown, t: (k: string, p?: Record<string, string | number>) => string): string {
  if (value === null || value === undefined || value === "") return t("agent.inherit.empty");
  if (typeof value === "boolean") return t(value ? "agent.inherit.yes" : "agent.inherit.no");
  if (Array.isArray(value)) return value.length === 0 ? t("agent.inherit.empty") : t("agent.inherit.items", { count: value.length });
  if (typeof value === "object") return (value as { color?: string }).color ? t(`agent.color.${(value as { color: string }).color}`) : t("agent.inherit.changed");
  const text = String(value).replace(/\s+/g, " ").trim();
  return text.length > 90 ? `${text.slice(0, 89)}…` : text;
}

/** Kto dziedziczy po tym agencie: dzieci bezpośrednie i dalsi potomkowie („przez …”). Pusta lista nic nie pokazuje. */
function InheritorsList({ agentId, version }: { agentId: string; version: number }) {
  const t = useT();
  const [items, setItems] = useState<RelatedItem[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [reload, setReload] = useState(0);
  const detach = async (child: AgentSummary) => {
    try {
      await api(`/agents/${child.id}/parent`, { method: "PUT", body: { parent_id: null } });
      setError(null);
      setReload((n) => n + 1);
    } catch (e) {
      setError(humanMessage(e));
    }
  };
  useEffect(() => {
    let stop = false;
    const walk = async (id: string, via: string | null, depth: number): Promise<RelatedItem[]> => {
      if (depth > 8) return [];
      const kids = await api<{ items: AgentSummary[] }>(`/agents/${id}/children`).then((r) => r.items, () => []);
      const out: RelatedItem[] = [];
      for (const k of kids) {
        out.push({
          id: k.id,
          name: k.name,
          kind: t("related.kind.agent"),
          detail: via ? t("agent.inheritors.via_agent", { name: via }) : t("agent.inheritors.via"),
          to: `/agents/${k.id}`,
          ...(via ? {} : { onRemove: () => void detach(k), removeLabel: t("agent.inheritors.detach", { name: k.name }) }),
        });
        out.push(...(await walk(k.id, k.name, depth + 1)));
      }
      return out;
    };
    void walk(agentId, null, 0).then((r) => !stop && setItems(r));
    return () => void (stop = true);
  }, [agentId, version, t, reload]);
  return (
    <>
      {error && <Alert>{error}</Alert>}
      <RelatedList
        label={t("agent.inheritors.title")}
        items={items}
        collapseKey="agent.inheritors"
        empty={t("agent.inheritors.empty")}
        actions={
          <LinkButton to={`/agents/${agentId}/child/new`} variant="ghost" aria-label={t("agent.child.create")}>
            <Plus size={14} aria-hidden />
          </LinkButton>
        }
      />
    </>
  );
}

/** Child agent: skąd dziedziczy, co nadpisał (z przywracaniem dziedziczenia) i odłączenie od parenta. */
function InheritanceCard({ agent, onChange }: { agent: AgentDetail; onChange: (a: AgentDetail) => void }) {
  const t = useT();
  const [error, setError] = useState<string | null>(null);
  const [parent, setParent] = useState<AgentDetail | null>(null);
  useEffect(() => {
    if (agent.parent_id) api<AgentDetail>(`/agents/${agent.parent_id}`).then(setParent, () => setParent(null));
  }, [agent.parent_id, agent.version]);
  if (!agent.parent_id) return null;

  const restore = async (field: keyof AgentSpec) => {
    if (!parent) return;
    try {
      onChange(await api<AgentDetail>(`/agents/${agent.id}`, { method: "PUT", body: { ...agent.spec, [field]: parent.spec[field] } }));
      setError(null);
    } catch (e) {
      setError(humanMessage(e));
    }
  };
  const detach = async () => {
    try {
      onChange(await api<AgentDetail>(`/agents/${agent.id}/parent`, { method: "PUT", body: { parent_id: null } }));
    } catch (e) {
      setError(humanMessage(e));
    }
  };
  return (
    <Card title={t("agent.inherit.title")} icon={GitBranch} collapseKey="agent.inherit">
      {error && <Alert>{error}</Alert>}
      <p className="text-sm">
        {t("agent.inherit.from")}{" "}
        <Link to={`/agents/${agent.parent_id}`} className="font-medium link">
          {agent.parent_name}
        </Link>
      </p>
      {agent.overridden_fields.length > 0 ? (
        <ul aria-label={t("agent.inherit.overridden")} className="divide-y divide-border">
          {agent.overridden_fields.map((f) => (
            <li key={f} className="flex items-start gap-2 py-2 text-sm">
              <span className="min-w-0 flex-1 space-y-0.5">
                <span className="block font-medium">{t(`agent.field.${f}`)}</span>
                <span className="block break-words text-xs text-muted">
                  {t("agent.inherit.parent_value")}: {parent ? brief(parent.spec[f], t) : "…"}
                </span>
                <span className="block break-words text-xs text-warning">
                  {t("agent.inherit.own_value")}: {brief(agent.spec[f], t)}
                </span>
              </span>
              <Button variant="ghost" onClick={() => void restore(f)}>
                <Undo2 size={14} aria-hidden />
                {t("agent.inherit.restore")}
              </Button>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-sm text-muted">{t("agent.inherit.all")}</p>
      )}
      {agent.inherited_fields.length > 0 && agent.overridden_fields.length > 0 && <p className="text-xs text-muted">{t("agent.inherit.rest", { fields: agent.inherited_fields.map((f) => t(`agent.field.${f}`)).join(", ") })}</p>}
      <Button onClick={() => void detach()}>
        <Unlink size={14} aria-hidden />
        {t("agent.inherit.detach")}
      </Button>
    </Card>
  );
}

/** Strona agenta `/agents/:agentId`: wszystkie ustawienia jako karty, zapis od razu po zmianie. */
export function AgentPage() {
  const t = useT();
  const { agentId = "" } = useParams();
  const navigate = useNavigate();
  const { agent, defaults, error, saveErrors, save, replace, sync } = useAgent(agentId);
  // ścieżki katalogów agenta widzi tylko administrator (backend zwraca 403 dla innych)
  const { can } = useCurrentUser();
  const dirs = useAgentDirs(agent?.id, can("user.manage"));
  const [deleting, setDeleting] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const remove = async () => {
    try {
      await api(`/agents/${agentId}`, { method: "DELETE" });
      navigate("/agents", { replace: true });
    } catch (e) {
      setActionError(humanMessage(e));
      setDeleting(false);
    }
  };

  const shownName = useLocalized(agent ? `agent:${agent.id}:name` : null, agent?.name ?? "");
  const shownParent = useLocalized(agent?.parent_id ? `agent:${agent.parent_id}:name` : null, agent?.parent_name ?? "…");
  // ekran zapisuje od razu, więc agent zmienia tylko opisy i wygląd: bez skilli, narzędzi i uprawnień
  const spec = agent?.spec;
  const put = (patch: Partial<AgentSpec>) => current.current && save({ ...current.current, ...patch });
  const current = useRef<AgentSpec | undefined>(spec);
  current.current = spec;
  useAssistantForm(
    spec
      ? {
          saves: true,
          fields: [
            textField("name", t("agent.name"), spec.name, (name) => put({ name: name.trim() })),
            textField("role", t("agent.role"), spec.role, (role) => put({ role })),
            textField("description", t("agent.description"), spec.description, (description) => put({ description })),
            textField("goal", t("agent.goal"), spec.goal ?? "", (goal) => put({ goal })),
            textField("output_template", t("agent.output.template"), spec.output_template, (output_template) => put({ output_template })),
            ...(["focus", "principle", "on_error"] as const).map((kind) =>
              textField(`rules_${kind}`, t(`agent.rules.${kind}`), rulesToMarkdown(spec.rules.filter((r) => r.kind === kind).map((r) => r.text)), (md) =>
                put({ rules: [...(current.current?.rules ?? []).filter((r) => r.kind !== kind), ...markdownToRules(md).map((text) => ({ kind, text }))] as AgentSpec["rules"] }),
              ),
            ),
            choiceField("effort", t("agent.effort"), spec.effort ?? "default", [{ value: "default", label: t("agent.effort.default") }, ...EFFORTS.map((e) => ({ value: e, label: t(`agent.effort.${e}`) }))], (v) => put({ effort: v === "default" ? null : (v as Effort) })),
            choiceField("memory_mode", t("agent.memory"), spec.memory_mode, (["remember", "forget"] as const).map((v) => ({ value: v, label: t(`agent.memory.${v}`) })), (v) => put({ memory_mode: v as AgentSpec["memory_mode"] })),
            flagField("desktop", t("agent.desktop"), spec.desktop === true, (desktop) => put({ desktop })),
            flagField("mobile", t("agent.mobile"), spec.mobile === true, (mobile) => put({ mobile })),
            choiceField("color", t("agent.avatar.color"), spec.avatar.color, COLORS.map((c) => ({ value: c, label: t(`agent.color.${c}`) })), (color) => put({ avatar: { ...current.current!.avatar, color: color as AgentSpec["avatar"]["color"] } })),
          ],
        }
      : null,
  );
  if (!agent) return error ? <Alert>{error}</Alert> : null;
  const s = agent.spec;

  return (
    <Page
      comments={{ kind: "agent", id: agent.id }}
      title={shownName}
      crumbs={[{ label: t("nav.agents"), to: "/agents" }, ...(agent.parent_id ? [{ label: shownParent, to: `/agents/${agent.parent_id}` }] : [])]}
      actions={
        <>
          <PresenceMark kind="agent" id={agent.id} />
          <ExportLink kind="agent" id={agent.id} name={agent.name} runtime={s.runtime} />
          <Button variant="ghost" aria-label={t("agent.delete")} onClick={() => setDeleting(true)}>
            <Trash2 size={14} aria-hidden />
          </Button>
          <LinkButton to={`/agents/${agent.id}/chat`} variant="primary">
            <MessageSquare size={14} aria-hidden />
            {t("agent.chat")}
          </LinkButton>
        </>
      }
    >
      {actionError && <Alert>{actionError}</Alert>}
      {saveErrors.length > 0 && <Alert>{saveErrors.join(" ")}</Alert>}
      <SyncNotice conflict={sync.conflict} stale={sync.stale} onLoad={sync.load} onOverwrite={sync.overwrite} />
      <InheritanceCard agent={agent} onChange={replace} />
      <DetailsCard agent={agent} defaults={defaults} save={save} />
      {/* Długie treści pracy agenta dostają każda osobny, pełny wiersz. */}
      <div className="grid grid-cols-1 gap-4">
        <Card title={t("agent.block.goal")} icon={Target} collapseKey="agent.goal">
          <RichTextField label={t("agent.goal")} value={s.goal ?? ""} placeholder={t("agent.goal.placeholder")} minRows={8} onCommit={(goal) => save({ ...s, goal })} />
        </Card>
        <RulesCard spec={s} save={save} />
        <Card title={t("agent.block.output")} icon={FileText} collapseKey="agent.output">
          <RichTextField label={t("agent.output.template")} value={s.output_template} placeholder={t("agent.output.placeholder")} minRows={8} onCommit={(output_template) => save({ ...s, output_template })} />
        </Card>
      </div>
      <CardGrid>
        <div className="lg:col-span-2">
          <SkillsCard spec={s} save={save} />
        </div>
        <div className="lg:col-span-2">
          <SubAgentsCard agent={agent} spec={s} save={save} />
        </div>
        <KnowledgeCard agent={agent} />
        <ToolsCard agent={agent} spec={s} />
        <div className="lg:col-span-2">
          <MemoryCard agentId={agent.id} remembers={s.memory_mode === "remember"} />
        </div>
        <div className="lg:col-span-2">
          <HistoryCard agentId={agent.id} />
        </div>
        <AdvancedOnly>
          <PromptCard agentId={agent.id} version={agent.version} />
        </AdvancedOnly>
      </CardGrid>
      <InheritorsList agentId={agent.id} version={agent.version} />
      <AuditCard
        audit={agent}
        extra={
          dirs && (
            <>
              <dt className="text-muted">{t("agent.dirs.home")}</dt>
              <dd className="break-words font-mono text-xs">{dirs.home_dir}</dd>
              <dt className="text-muted">{t("agent.dirs.run")}</dt>
              <dd className="break-words font-mono text-xs">
                {dirs.last_workdir ?? t("agent.dirs.none")}
              </dd>
            </>
          )
        }
      />
      <ConfirmDialog open={deleting} onOpenChange={setDeleting} title={t("agent.delete_title")} message={t("agent.delete_confirm", { name: agent.name })} confirmLabel={t("common.delete")} onConfirm={remove} />
    </Page>
  );
}
