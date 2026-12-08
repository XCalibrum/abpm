# SPDX-License-Identifier: LicenseRef-ABPM
"""Zakres „processes”: dziennik zadań AI w rozmowie. Superagent pokazuje, co AI robiła i z jakim skutkiem
(przebiegi agentów oraz krótkie wywołania: pomoc przy tekście, dane przygotowane w procesie). Tylko odczyt."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from modules import identity, mcp_gateway, runtime
from modules.builder.helpers import actor_for

ACTIVITY_TOOLS = ("builder_list_ai_activity",)
PERMISSION = identity.Permission.PROCESS_RUN
KINDS = (
    "process",
    "chat",
    "repair",
    "delegation",
    "agent",
    "text_assist",
    "process_ai",
    "designer",
)


def activity_tools(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> dict[str, mcp_gateway.BuiltinTool]:
    async def list_activity(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        limit = max(1, min(int(args.get("limit") or 20), 50))
        kind = str(args.get("kind") or "")
        status = str(args.get("status") or "")
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, PERMISSION)
            admin = identity.access.is_admin(actor)
            runs = (
                select(runtime.AgentRun).order_by(runtime.AgentRun.created_at.desc()).limit(limit)
            )
            calls = select(runtime.AiCall).order_by(runtime.AiCall.created_at.desc()).limit(limit)
            if kind:
                runs = runs.where(runtime.AgentRun.kind == kind)
                calls = calls.where(runtime.AiCall.kind == kind)
            if status:
                runs = runs.where(runtime.AgentRun.status == status)
                calls = calls.where(runtime.AiCall.status == status)
            if not admin:
                runs = runs.where(runtime.AgentRun.owner_id == actor.user_id)
                calls = calls.where(runtime.AiCall.owner_id == actor.user_id)
            items = [
                {
                    "kind": r.kind,
                    "status": r.status,
                    "agent_id": r.agent_id,
                    "runtime": r.runtime,
                    "model": r.model,
                    "at": r.created_at.isoformat(),
                    "error": (r.error or "")[:200] or None,
                    "link": f"/runs/{r.context_ref}" if r.context_ref else f"/agents/{r.agent_id}",
                }
                for r in await s.scalars(runs)
            ] + [
                {
                    "kind": c.kind,
                    "status": c.status,
                    "runtime": c.runtime,
                    "model": c.model,
                    "at": c.created_at.isoformat(),
                    "duration_ms": c.duration_ms,
                    "link": f"/runs/{c.context_ref}" if c.context_ref else None,
                }
                for c in await s.scalars(calls)
            ]
        items.sort(key=lambda x: str(x["at"]), reverse=True)
        return {"items": items[:limit], "view": "/log"}

    return {
        "builder_list_ai_activity": mcp_gateway.BuiltinTool(
            name="builder_list_ai_activity",
            description=(
                "Dziennik zadań AI (ekran Dziennik na żywo): ostatnie przebiegi agentów i krótkie wywołania AI, "
                "najnowsze pierwsze. Filtry: kind (process, chat, repair, delegation, agent, text_assist, "
                "process_ai, designer), status (succeeded, failed, cancelled, timeout), limit do 50."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "kind": {"type": "string", "enum": list(KINDS)},
                    "status": {"type": "string"},
                    "limit": {"type": "integer"},
                },
            },
            handler=list_activity,
            read_only=True,
        ),
    }
