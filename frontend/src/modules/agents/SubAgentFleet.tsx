// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useState } from "react";
import { api } from "@/shared/api";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import type { AgentDetail } from "./agentsApi";
import { Octopus } from "./Octopus";
import { useAgentActivity } from "./useAgentActivity";

/** Ile poziomów małych ośmiorniczek rysujemy (zgodnie z domyślną głębokością delegacji); reszta to licznik „+N”. */
export const MAX_FLEET_LEVELS = 3;
const SIZE = ["w-14", "w-10", "w-8"] as const;

function countBelow(detail: AgentDetail | null): number {
  return detail?.spec.sub_agents?.length ?? 0;
}

/**
 * Mała ośmiorniczka sub-agenta. Spokojna (przygaszona, delikatne kołysanie), gdy agent nic nie robi,
 * a ożywiona (macki w ruchu, pełny kolor), gdy ma uruchomienia w toku. Pod nią jej własne dzieci, mniejsze.
 */
function Mini({ agentId, level, trail }: { agentId: string; level: number; trail: string[] }) {
  const t = useT();
  const [detail, setDetail] = useState<AgentDetail | null>(null);
  const activity = useAgentActivity(agentId);
  useEffect(() => {
    api<AgentDetail>(`/agents/${agentId}`).then(setDetail, () => setDetail(null));
  }, [agentId]);
  if (!detail) return null;
  const working = (activity?.running ?? 0) > 0;
  const kids = (detail.spec.sub_agents ?? []).map((r) => r.agent_id).filter((id) => !trail.includes(id));
  const last = level >= MAX_FLEET_LEVELS - 1;
  return (
    <li className="flex flex-col items-center gap-0.5" data-state={working ? "working" : "idle"} data-level={level}>
      <Octopus
        color={detail.spec.avatar.color}
        skills={0}
        tools={0}
        knowledge={0}
        memory="remember"
        load={working ? 1 : 0}
        className={cn(SIZE[Math.min(level, SIZE.length - 1)], "transition-opacity", working ? "opacity-100" : "opacity-50")}
      />
      <span className="max-w-20 truncate text-[10px] text-muted" title={detail.name}>
        {detail.name}
      </span>
      <span className="sr-only">{working ? t("agent.fleet.working") : t("agent.fleet.idle")}</span>
      {kids.length > 0 &&
        (last ? (
          <span className="text-[10px] text-muted" data-testid="fleet-more">
            {t("agent.fleet.more", { count: kids.length })}
          </span>
        ) : (
          <ul className="flex flex-wrap items-start justify-center gap-1">
            {kids.map((id) => (
              <Mini key={id} agentId={id} level={level + 1} trail={[...trail, id]} />
            ))}
          </ul>
        ))}
    </li>
  );
}

/** Sub-agenci agenta jako małe ośmiorniczki obok dużej (po jednej na sub-agenta, dziedzice jeszcze mniejsi). */
export function SubAgentFleet({ agent }: { agent: AgentDetail }) {
  const t = useT();
  const ids = (agent.spec.sub_agents ?? []).map((r) => r.agent_id);
  if (countBelow(agent) === 0) return null;
  return (
    <ul aria-label={t("agent.fleet.label")} className="flex max-w-56 flex-wrap items-start justify-center gap-2" data-testid="sub-agent-fleet">
      {ids.map((id) => (
        <Mini key={id} agentId={id} level={0} trail={[agent.id, id]} />
      ))}
    </ul>
  );
}
