# SPDX-License-Identifier: LicenseRef-ABPM
"""Etykieta pochodzenia przebiegu agenta: najgorsze z tego, co agent dotąd przeczytał.

Model nie rozdziela rozkazów od danych, więc po przeczytaniu obcego tekstu cały dalszy wynik agenta jest obcy. Etykieta
w trakcie przebiegu tylko się pogarsza.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.taint import CLEAN, ORDER, Mark, clean_label, join, sources_from_json, sources_to_json
from modules.runtime.models import AgentRun


def of_run(run: AgentRun) -> Mark | None:
    """Etykieta przebiegu albo ``None``, gdy powstał przed wprowadzeniem etykiet."""
    label = clean_label(run.taint)
    return None if label is None else Mark(label, sources_from_json(run.taint_sources))


async def at_start(
    s: AsyncSession,
    given: Mark | None,
    *,
    parent: AgentRun | None,
    conversation_id: str | None,
    session_id: str | None,
) -> Mark:
    """Etykieta początkowa: to, co podał wołający, kontekst rodzica (delegacja) i wcześniejsze tury tej samej sesji."""
    marks = [given or CLEAN, of_run(parent) if parent is not None else None]
    if session_id and conversation_id:
        earlier = await s.scalars(
            select(AgentRun)
            .where(AgentRun.conversation_id == conversation_id, AgentRun.session_id == session_id)
            .order_by(AgentRun.created_at.desc())
            .limit(1)  # każda tura dziedziczy po poprzedniej, więc wystarcza ostatnia
        )
        marks += [of_run(r) for r in earlier]
    return join(*marks).unconfirmed()


def values(mark: Mark) -> dict[str, Any]:
    return {"taint": mark.label, "taint_sources": sources_to_json(mark.sources) or None}


async def worsen(s: AsyncSession, run_id: str, mark: Mark) -> None:
    """Dopisuje pochodzenie przeczytanych danych (bez commitu). Etykieta zmienia się jednym warunkowym zapisem,
    więc równoległe wyniki narzędzi nie mogą jej poprawić."""
    run = await s.get(AgentRun, run_id, populate_existing=True)
    if run is None:
        return
    before = of_run(run) or CLEAN
    after = join(before, mark)
    if after.label != run.taint:
        better = ORDER[: ORDER.index(after.label)]
        await s.execute(
            update(AgentRun)
            .where(AgentRun.id == run_id, or_(AgentRun.taint.is_(None), AgentRun.taint.in_(better)))
            .values(taint=after.label)
        )
    if after.sources != before.sources:
        await s.execute(
            update(AgentRun)
            .where(AgentRun.id == run_id)
            .values(taint_sources=sources_to_json(after.sources))
        )
