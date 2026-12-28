# SPDX-License-Identifier: LicenseRef-ABPM
"""Przebiegi, których treść zna dany przebieg: rodzice (delegacja, kopia) i wcześniejsze tury tej samej rozmowy."""

from __future__ import annotations

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from modules.runtime.models import AgentRun

MAX_DEPTH = 10


async def lineage(sessionmaker: async_sessionmaker[AsyncSession], run_id: str) -> list[str]:
    async with sessionmaker() as s:
        ids = [run_id]
        sessions: set[str] = set()
        conversations: set[str] = set()
        run = await s.get(AgentRun, run_id)
        while run is not None and len(ids) <= MAX_DEPTH:
            sessions.add(run.session_id)
            if run.conversation_id:
                conversations.add(run.conversation_id)
            if not run.parent_run_id:
                break
            ids.append(run.parent_run_id)
            run = await s.get(AgentRun, run.parent_run_id)
        clauses = []
        if sessions:
            clauses.append(AgentRun.session_id.in_(sessions))
        if conversations:
            clauses.append(AgentRun.conversation_id.in_(conversations))
        if clauses:
            ids += list(await s.scalars(select(AgentRun.id).where(or_(*clauses)).limit(2000)))
        return list(dict.fromkeys(ids))
