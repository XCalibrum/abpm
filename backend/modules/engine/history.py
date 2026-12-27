# SPDX-License-Identifier: LicenseRef-ABPM
"""Wyniki pracy agenta w przebiegach jako narzędzie MCP ``agent_runs_search``.

Rozmowa z agentem (i jego kolejne zadania) może zapytać o to, co agent zrobił w procesach: kroki, które wykonał,
ich wyniki i dane. Agent widzi tylko przebiegi użytkownika, w którego imieniu pracuje (administrator wszystkie).
"""

from __future__ import annotations

import re
from datetime import timedelta
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import defer

from app.core.db import utcnow
from app.core.redaction import redact_text
from app.core.text import folded
from modules import agents, identity, mcp_gateway
from modules.engine.models import ProcessRun, StepRun
from modules.runtime import AgentRun

RUN_TOOLS = ("agent_runs_search",)
MAX_LIMIT = 20
MAX_WORDS = 12
_WORD = re.compile(r"[\wąćęłńóśźż]{2,}", re.IGNORECASE)


def tools_for(spec: agents.AgentSpec) -> list[str]:
    """Agent z pamięcią (``remember``) może przeszukiwać wyniki swojej pracy, zapominalski nie."""
    return list(RUN_TOOLS) if spec.memory_mode == "remember" else []


async def search(
    s: AsyncSession,
    *,
    agent_id: str,
    user_id: str | None,
    query: str = "",
    days: int = 30,
    limit: int = 10,
) -> list[dict[str, Any]]:
    """Kroki przebiegów wykonane przez agenta, najnowsze pierwsze, opcjonalnie zawierające wszystkie słowa."""
    since = utcnow() - timedelta(days=max(1, min(days, 365)))
    stmt = (
        select(StepRun, ProcessRun)
        .options(defer(ProcessRun.state), defer(ProcessRun.input), defer(ProcessRun.spec))
        .join(ProcessRun, ProcessRun.id == StepRun.run_id)
        .join(AgentRun, AgentRun.id == StepRun.agent_run_id)
        .where(
            AgentRun.agent_id == agent_id,
            StepRun.started_at >= since,
            ProcessRun.world_id.is_(None),  # przebiegi próbne nie są pamięcią agenta
        )
        .order_by(StepRun.started_at.desc())
        .limit(max(1, limit))
    )
    admin = False
    if user_id:
        user = await s.get(identity.User, user_id)
        admin = user is not None and identity.access.is_admin(await identity.principal_for(s, user))
    if not admin:
        stmt = stmt.where(ProcessRun.owner_id == (user_id or ""))
    # słowa filtruje baza, żeby starsze pasujące kroki nie ginęły za limitem przeglądanych
    for word in list(dict.fromkeys(w.lower() for w in _WORD.findall(query)))[:MAX_WORDS]:
        fields = (
            ProcessRun.name,
            StepRun.title,
            func.coalesce(ProcessRun.summary, ""),
            StepRun.output,
        )
        stmt = stmt.where(or_(*(folded(f, word).contains(word, autoescape=True) for f in fields)))
    return [
        {
            "at": step.started_at,
            "process": run.name,
            "run_id": run.id,
            "step": step.title,
            "status": step.status,
            "summary": run.summary,
            "output": step.output,
        }
        for step, run in (await s.execute(stmt)).all()
    ]


def format_hits(hits: list[dict[str, Any]]) -> str:
    if not hits:
        return "Brak wyników pracy w przebiegach dla tego zapytania."
    return "\n\n".join(
        f"[{h['at']:%Y-%m-%d %H:%M}] Proces „{h['process']}”, krok „{h['step']}” ({h['status']}), "
        f"przebieg /runs/{h['run_id']}"
        + (f"\nZadanie: {h['summary']}" if h["summary"] else "")
        + f"\nWynik:\n{redact_text(h['output'])[:1500]}"
        for h in hits
    )


def builtins(sessionmaker: async_sessionmaker[AsyncSession]) -> dict[str, mcp_gateway.BuiltinTool]:
    """``agent_runs_search`` (rejestrowane w ``app/wiring.py``)."""

    async def search_tool(grant: mcp_gateway.Grant, args: dict[str, Any]) -> str:
        if not grant.agent_id:
            return "Brak agenta w przepustce."
        try:
            limit = max(1, min(int(args.get("limit", 10)), MAX_LIMIT))
            days = int(args.get("days", 30))
        except (TypeError, ValueError):
            return "limit i days muszą być liczbami."
        async with sessionmaker() as s:
            hits = await search(
                s,
                agent_id=grant.agent_id,
                user_id=grant.user_id,
                query=str(args.get("query", "")),
                days=days,
                limit=limit,
            )
        return format_hits(hits)

    return {
        "agent_runs_search": mcp_gateway.BuiltinTool(
            name="agent_runs_search",
            description=(
                "Przeszukaj wyniki swojej pracy w procesach: kroki, które wykonałeś, z datą, procesem, wynikiem i danymi. "
                "Użyj, gdy użytkownik pyta, co zrobiłeś albo jakie dane przetworzyłeś (np. jakie faktury dziś sprawdziłeś). "
                "query: słowa do znalezienia (puste = najnowsze), days: ile dni wstecz (domyślnie 30), limit: do 20."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Słowa kluczowe (puste = najnowsze)",
                    },
                    "days": {"type": "integer", "minimum": 1, "maximum": 365},
                    "limit": {"type": "integer", "minimum": 1, "maximum": MAX_LIMIT},
                },
            },
            handler=search_tool,
        )
    }
