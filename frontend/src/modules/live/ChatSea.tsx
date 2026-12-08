// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useState } from "react";
import { isAlias, type AgentSummary } from "@/modules/agents/agentsApi";
import { lookOf, useOctopusLooks } from "@/modules/agents/octopusLook";
import { liveClient, useLive } from "@/shared/live";
import { readEffects } from "./liveSettings";
import { SeaScene, type AgentTraits } from "./SeaScene";

/** Jak długo scena zostaje po ostatnim statku rozmowy (uderzenie macki i zatopienie trwają kilka sekund). */
const LINGER_MS = 4500;

/**
 * Mała scena w czacie: jedna ośmiornica agenta i statki tylko z tej rozmowy, zasilane tym samym strumieniem co Zatoka.
 * Zwija się do zera, gdy rozmowa nie ma aktywnych statków. Zakończone wcześniej odpowiedzi nie dostają animacji.
 */
export function ChatSea({ agent, conversationId }: { agent: AgentSummary; conversationId: string | undefined }) {
  const state = useLive();
  const active = !!conversationId && Object.values(state.runs).some((r) => r.conversation_id === conversationId);
  const [linger, setLinger] = useState(false);
  useEffect(() => {
    if (active) {
      setLinger(true);
      return;
    }
    const timer = setTimeout(() => setLinger(false), LINGER_MS);
    return () => clearTimeout(timer);
  }, [active]);
  const open = active || linger;
  const look = lookOf(useOctopusLooks(), agent.runtime);
  const traits: Record<string, AgentTraits> = {
    [agent.id]: { skills: agent.skill_count, tools: agent.tool_count, knowledge: agent.knowledge_count, model: isAlias(agent.model) ? agent.model : "sonnet", memory: agent.memory_mode, accessory: look.accessory, eyes: look.eyes },
  };
  return (
    <div className="overflow-hidden transition-[height] duration-300" style={{ height: open ? "7.5rem" : 0 }} data-testid="chat-sea" data-open={open ? "1" : "0"}>
      {conversationId && <SeaScene client={liveClient} conversationId={conversationId} traits={traits} effects={readEffects()} className="h-[7.5rem] rounded-md" />}
    </div>
  );
}
