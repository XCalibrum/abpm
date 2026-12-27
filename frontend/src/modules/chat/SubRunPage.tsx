// SPDX-License-Identifier: LicenseRef-ABPM
// Podczat zlecenia: przebieg sub-agenta w rozmowie, tylko do odczytu, ze ścieżką powrotu.
import { useCallback, useEffect, useMemo, useState } from "react";
import { useParams } from "react-router-dom";
import { AgentAvatar } from "@/modules/agents/AgentAvatar";
import type { AgentDetail } from "@/modules/agents/agentsApi";
import { PageHeader } from "@/modules/design_system";
import type { CatalogTool } from "@/modules/services/McpPage";
import { AdvancedOnly } from "@/modules/shell";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import type { ConversationDetail } from "./chatApi";
import { DelegationStatus, SubRunBase, SubRunTimeline, type DelegationDetail } from "./Delegations";

export function SubRunPage() {
  const t = useT();
  const { agentId = "", conversationId = "", runId = "" } = useParams();
  const [agent, setAgent] = useState<AgentDetail | null>(null);
  const [title, setTitle] = useState("");
  const [detail, setDetail] = useState<DelegationDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [labels, setLabels] = useState<Record<string, string>>({});
  const [changes, setChanges] = useState(0);
  const onStatus = useCallback(() => setChanges((n) => n + 1), []);

  useEffect(() => {
    api<AgentDetail>(`/agents/${agentId}`).then(setAgent, () => undefined);
    api<{ items: CatalogTool[] }>("/mcp/tools").then(
      (r) => setLabels(Object.fromEntries(r.items.map((x) => [x.name, `${x.service_name} · ${x.title}`]))),
      () => undefined,
    );
  }, [agentId]);

  useEffect(() => {
    setDetail(null);
    setError(null);
  }, [conversationId, runId]);
  useEffect(() => {
    let live = true;
    // zlecenie musi należeć do tej rozmowy, a rozmowa do pytającego
    Promise.all([api<ConversationDetail>(`/conversations/${conversationId}`), api<DelegationDetail>(`/runs/${runId}/delegation`)]).then(
      ([conv, d]) => {
        if (!live) return;
        if (d.trail[0]?.conversation_id !== conversationId) return setError(t("delegation.not_here"));
        setTitle(conv.title);
        setDetail(d);
      },
      (e: unknown) => live && setError(humanMessage(e)),
    );
    return () => {
      live = false;
    };
  }, [conversationId, runId, changes, t]);

  const chat = `/agents/${agentId}/chat/${conversationId}`;
  const crumbs = useMemo(
    () => [
      { label: t("nav.agents"), to: "/agents" },
      { label: agent?.name ?? "…", to: `/agents/${agentId}` },
      { label: title || t("chat.title"), to: chat },
      ...(detail?.trail.slice(1).map((x) => ({ label: x.agent_name, to: `${chat}/sub/${x.id}` })) ?? []),
    ],
    [agent?.name, agentId, chat, title, detail, t],
  );
  const run = detail?.run;
  const boss = detail?.trail[detail.trail.length - 1];
  return (
    <section className="space-y-4">
      <PageHeader title={run ? t("delegation.title", { name: run.agent_name }) : t("delegation.list")} crumbs={crumbs} />
      {error && (
        <p role="alert" className="rounded-md border border-danger/50 bg-danger/10 px-3 py-1.5 text-sm text-danger">
          {error}
        </p>
      )}
      {run && (
        <div className="space-y-4 rounded-lg border border-border bg-surface p-4">
          <div className="flex flex-wrap items-center gap-2">
            <AgentAvatar id={run.agent_id} name={run.agent_name} color={run.agent_color} size={32} />
            <p className="min-w-0 flex-1 break-words text-sm font-semibold">{run.agent_name}</p>
            <DelegationStatus status={run.status} />
          </div>
          <section aria-label={t("delegation.task")} className="ml-auto w-fit max-w-[85%] space-y-1 rounded-lg bg-accent/10 px-3 py-2">
            <h3 className="text-xs font-semibold text-muted">{t("delegation.task_from", { name: boss?.agent_name ?? "" })}</h3>
            <p className="whitespace-pre-wrap break-words text-sm">{run.task}</p>
          </section>
          <SubRunBase.Provider value={`${chat}/sub`}>
            <SubRunTimeline key={runId} runId={runId} labels={labels} onStatus={onStatus} />
          </SubRunBase.Provider>
          <AdvancedOnly>
            <p className="text-[11px] text-muted">
              {[run.num_turns !== null && t("chat.meta.turns", { n: run.num_turns }), run.cost_usd !== null && `$${run.cost_usd.toFixed(4)}`].filter(Boolean).join(" · ")}
            </p>
          </AdvancedOnly>
        </div>
      )}
    </section>
  );
}
