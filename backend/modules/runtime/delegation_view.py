# SPDX-License-Identifier: LicenseRef-ABPM
"""Podgląd delegacji dla czatu: zlecenia przebiegu (dzieci) i ścieżka od rozmowy do zlecenia.

Stan bierze się z ``agent_runs``, nie ze zdarzeń ``delegation``: zdarzenie końca ginie, gdy rodzic zostanie
przerwany, a stan przebiegu dziecka zostaje. Polecenie, wynik i błąd są maskowane jak zdarzenia w głównym czacie.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.redaction import redact
from modules import agents
from modules.identity import Principal
from modules.runtime import visibility
from modules.runtime.models import AgentRun

TASK_PREVIEW = 2000
RESULT_PREVIEW = 500
#: zabezpieczenie przed pętlą w danych, sama delegacja ma dużo mniejszy limit głębokości
MAX_TRAIL = 50


def _masked(value: str | None, limit: int | None) -> str | None:
    if value is None:
        return None
    text = str(redact(value, text=True))
    return text if limit is None or len(text) <= limit else text[: limit - 1] + "…"


async def _item(s: AsyncSession, run: AgentRun, *, full: bool = False) -> dict[str, Any]:
    agent = await s.get(agents.Agent, run.agent_id)
    task = run.delegation_task if run.delegation_task is not None else run.prompt
    return {
        "id": run.id,
        "parent_run_id": run.parent_run_id,
        "fork": run.forked_from is not None,
        "conversation_id": run.conversation_id,
        "agent_id": run.agent_id,
        "agent_name": agent.name if agent else "",
        "agent_color": str((agent.spec.get("avatar") or {}).get("color", "blue"))
        if agent
        else "blue",
        "status": run.status,
        "task": _masked(task, None if full else TASK_PREVIEW),
        "result": _masked(run.result_text, None if full else RESULT_PREVIEW),
        "error": _masked(run.error, None),
        "cost_usd": run.cost_usd,
        "num_turns": run.num_turns,
        "created_at": run.created_at,
        "started_at": run.started_at,
        "finished_at": run.finished_at,
    }


async def children(s: AsyncSession, me: Principal, run: AgentRun) -> list[dict[str, Any]]:
    """Zlecenia danego przebiegu w kolejności zlecania (wywołujący sprawdził dostęp do ``run``)."""
    rows = await s.scalars(
        select(AgentRun)
        .where(AgentRun.parent_run_id == run.id)
        .order_by(AgentRun.created_at, AgentRun.id)
    )
    return [await _item(s, r) for r in list(rows) if await visibility.can_access(s, me, r)]


async def detail(s: AsyncSession, me: Principal, run: AgentRun) -> dict[str, Any]:
    """Jedno zlecenie z pełnym poleceniem i wynikiem oraz ``trail``: przodkowie od przebiegu głównego.
    Każdy przodek musi być dostępny dla pytającego, inaczej 404."""
    trail: list[AgentRun] = []
    current = run
    while current.parent_run_id and len(trail) < MAX_TRAIL:
        parent = await s.get(AgentRun, current.parent_run_id)
        if parent is None:
            break
        current = await visibility.ensure(s, me, parent)
        trail.append(current)
    return {
        "run": await _item(s, run, full=True),
        "trail": [await _item(s, r) for r in reversed(trail)],
    }
