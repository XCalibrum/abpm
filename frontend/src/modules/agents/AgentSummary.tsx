// SPDX-License-Identifier: LicenseRef-ABPM
import { BookOpen, FileText, ListChecks, Maximize2, Pencil, Sparkles, Target, Wrench, type LucideIcon } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { LinkButton, Modal, RichTextView } from "@/modules/design_system";
import { api } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { AgentAvatar } from "./AgentAvatar";
import { isAlias, rulesToMarkdown, type AgentDetail, type RuleKind } from "./agentsApi";

const RULE_KINDS: RuleKind[] = ["focus", "principle", "on_error"];

function Section({ icon: Icon, title, children }: { icon: LucideIcon; title: string; children: ReactNode }) {
  return (
    <section aria-label={title} className="space-y-1.5">
      <h3 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-muted">
        <Icon size={13} aria-hidden />
        {title}
      </h3>
      {children}
    </section>
  );
}

function Bullets({ items }: { items: string[] }) {
  return (
    <ul className="space-y-0.5 pl-5 text-sm">
      {items.map((it, i) => (
        <li key={i} className="list-disc break-words marker:text-accent">
          {it}
        </li>
      ))}
    </ul>
  );
}

function useAgentDetail(agentId: string) {
  const [agent, setAgent] = useState<AgentDetail | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    api<AgentDetail>(`/agents/${agentId}`).then(setAgent, () => setFailed(true));
  }, [agentId]);
  return { agent, failed };
}

function toolNames(agent: AgentDetail, t: ReturnType<typeof useT>) {
  return [
    ...(agent.effective_tools ?? []).filter((x) => !x.missing).map((x) => x.title),
    ...(agent.effective_mcp ?? []).filter((x) => !x.missing).map((x) => x.name ?? ""),
    ...(agent.effective_builtin ?? []).map((g) => t(`agent.builtin.${g.key}`)),
  ].filter(Boolean);
}

function Header({ agent }: { agent: AgentDetail }) {
  const t = useT();
  const s = agent.spec;
  return (
    <div className="flex items-start gap-3">
      <AgentAvatar id={agent.id} name={agent.name} color={s.avatar.color} size={40} />
      <div className="min-w-0 flex-1">
        <p className="truncate font-semibold">{agent.name}</p>
        {s.role && <p className="text-sm text-muted">{s.role}</p>}
        <p className="text-xs text-muted">{[s.model ? (isAlias(s.model) ? t(`model.${s.model}`) : s.model) : t("agent.model.default_short"), s.effort && s.runtime !== "openai-compatible" ? t(`agent.effort.${s.effort}`) : "", t(`agent.memory.${s.memory_mode}`), s.anonymize ? t("agent.memory.anonymize") : ""].filter(Boolean).join(" · ")}</p>
      </div>
    </div>
  );
}

/** Cały agent tylko do odczytu (okno z ustawień kroku): kim jest, główne zadanie, zasady, forma wyniku, możliwości. */
function AgentView({ agent }: { agent: AgentDetail }) {
  const t = useT();
  const s = agent.spec;
  const tools = toolNames(agent, t);
  const empty = <p className="text-sm text-muted">—</p>;
  return (
    <div className="space-y-5">
      <Header agent={agent} />
      {s.description && <p className="whitespace-pre-wrap break-words text-sm">{s.description}</p>}
      <div className="grid gap-4 lg:grid-cols-3">
        <div className="rounded-lg border border-border p-3">
          <Section icon={Target} title={t("agent.block.goal")}>
            {s.goal ? <RichTextView value={s.goal} label={t("agent.block.goal")} /> : empty}
          </Section>
        </div>
        <div className="rounded-lg border border-border p-3">
          <Section icon={ListChecks} title={t("agent.block.rules")}>
            {s.rules.length === 0
              ? empty
              : RULE_KINDS.map((kind) => {
                  const texts = s.rules.filter((r) => r.kind === kind).map((r) => r.text);
                  return texts.length ? (
                    <div key={kind}>
                      <p className="text-xs font-medium text-muted">{t(`agent.rules.${kind}`)}</p>
                      <RichTextView value={rulesToMarkdown(texts)} label={t(`agent.rules.${kind}`)} />
                    </div>
                  ) : null;
                })}
          </Section>
        </div>
        <div className="rounded-lg border border-border p-3">
          <Section icon={FileText} title={t("agent.block.output")}>
            {s.output_template ? <RichTextView value={s.output_template} label={t("agent.block.output")} /> : empty}
          </Section>
        </div>
      </div>
      <div className="grid gap-4 sm:grid-cols-3">
        <Section icon={Sparkles} title={t("agent.block.skills")}>
          {agent.resolved_skills.length ? <Bullets items={agent.resolved_skills.map((k) => k.name ?? "").filter(Boolean)} /> : empty}
        </Section>
        <Section icon={Wrench} title={t("agent.block.tools")}>
          {tools.length ? <Bullets items={tools} /> : empty}
        </Section>
        <Section icon={BookOpen} title={t("agent.block.knowledge")}>
          {(agent.effective_knowledge ?? []).length ? <Bullets items={(agent.effective_knowledge ?? []).map((k) => k.title ?? "").filter(Boolean)} /> : empty}
        </Section>
      </div>
    </div>
  );
}

/**
 * Podsumowanie agenta tylko do odczytu obok ustawień kroku procesu: kim jest, główne zadanie, zasady, możliwości —
 * żeby w procesie dopisywać tylko dodatkowy focus. Pełny podgląd otwiera się w oknie (bez wychodzenia z procesu),
 * edycja agenta — z okna.
 */
export function AgentSummary({ agentId }: { agentId: string }) {
  const t = useT();
  const { agent, failed } = useAgentDetail(agentId);
  const [open, setOpen] = useState(false);
  if (failed) return <p className="text-sm text-warning">{t("process.pool.missing")}</p>;
  if (!agent) return null;
  const s = agent.spec;
  const tools = toolNames(agent, t);
  return (
    <aside aria-label={t("agent.summary", { name: agent.name })} className="space-y-4 rounded-lg border border-border bg-surface p-4">
      <div className="flex items-start gap-2">
        <div className="min-w-0 flex-1">
          <Header agent={agent} />
        </div>
        <button type="button" onClick={() => setOpen(true)} aria-label={t("agent.summary.open")} title={t("agent.summary.open")} className="rounded p-1 text-muted hover:bg-raised hover:text-accent">
          <Maximize2 size={15} aria-hidden />
        </button>
      </div>
      {s.description && <p className="whitespace-pre-wrap break-words text-sm">{s.description}</p>}
      {s.goal && (
        <Section icon={Target} title={t("agent.block.goal")}>
          <div className="max-h-48 overflow-hidden [mask-image:linear-gradient(to_bottom,black_75%,transparent)]">
            <RichTextView value={s.goal} label={t("agent.block.goal")} />
          </div>
        </Section>
      )}
      {s.rules.length > 0 && (
        <Section icon={ListChecks} title={t("agent.block.rules")}>
          <Bullets items={s.rules.map((r) => r.text.split("\n")[0] ?? "")} />
        </Section>
      )}
      {agent.resolved_skills.length > 0 && (
        <Section icon={Sparkles} title={t("agent.block.skills")}>
          <Bullets items={agent.resolved_skills.map((k) => k.name ?? "").filter(Boolean)} />
        </Section>
      )}
      {tools.length > 0 && (
        <Section icon={Wrench} title={t("agent.block.tools")}>
          <Bullets items={tools} />
        </Section>
      )}
      <Modal
        open={open}
        onOpenChange={setOpen}
        title={agent.name}
        actions={
          <LinkButton to={`/agents/${agent.id}`} variant="secondary">
            <Pencil size={14} aria-hidden />
            {t("agent.edit")}
          </LinkButton>
        }
      >
        <AgentView agent={agent} />
      </Modal>
    </aside>
  );
}
