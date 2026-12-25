# SPDX-License-Identifier: LicenseRef-ABPM
"""Czat w edytorze procesu: człowiek mówi, co ma się zmienić, a agent z pełnym zakresem Budowniczego zmienia szkic.

Rozmowa ma ``process_id`` otwartego procesu. Tylko ten jeden szkic wolno w niej zmieniać mimo, że nie powstał w tej
rozmowie (``guard.py``). Publikacja, usunięcie i widoczność procesu zostają człowiekowi.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import DomainError
from modules import agents, chat, identity, processes, runtime
from modules.builder.service import GUIDE_SCOPES, is_guide

P = identity.Permission


async def _capable(s: AsyncSession, agent: agents.Agent) -> bool:
    return is_guide(await agents.resolve(s, agents.AgentSpec.model_validate(agent.spec)))


async def capable_agents(s: AsyncSession, actor: identity.Principal) -> list[agents.Agent]:
    """Widoczni agenci, którzy potrafią zbudować w XBPM wszystko (każdy zakres Budowniczego)."""
    visible = await agents.list_agents(s, actor)
    # zakresy pochodzą wyłącznie ze skilli, więc jedno zapytanie odsiewa resztę agentów
    skills = await agents.skills_by_id(
        s, list({sid for a in visible for sid in a.spec.get("skills") or []})
    )
    out = []
    for agent in visible:
        scopes = {
            scope
            for sid in agent.spec.get("skills") or []
            if sid in skills
            for scope in skills[sid].builder or []
        }
        if scopes >= GUIDE_SCOPES:
            out.append(agent)
    return out


async def _offered(
    s: AsyncSession, actor: identity.Principal, process: processes.Process
) -> list[agents.Agent]:
    """Agenci do czatu przy tym procesie. Kto nie może zmieniać procesu, nie dostaje żadnego."""
    allowed = (
        actor.can(P.AGENT_RUN)
        and actor.can(P.PROCESS_MANAGE)
        and identity.access.can_edit(actor, process.owner_id)
    )
    return await capable_agents(s, actor) if allowed else []


def _agent_out(agent: agents.Agent) -> dict[str, Any]:
    color = agents.AgentSpec.model_validate(agent.spec).avatar.color
    return {"agent_id": agent.id, "name": agent.name, "color": color}


async def agent_page(
    s: AsyncSession,
    actor: identity.Principal,
    process_id: str,
    *,
    q: str = "",
    ids: str = "",
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    """Strona agentów do okna wyboru."""
    found = await _offered(s, actor, await processes.get_for(s, actor, process_id))
    if ids:
        wanted = set(ids.split(","))
        found = [a for a in found if a.id in wanted]
    if q.strip():
        found = [a for a in found if q.strip().lower() in a.name.lower()]
    return {"items": [_agent_out(a) for a in found[offset : offset + limit]], "total": len(found)}


async def overview(s: AsyncSession, actor: identity.Principal, process_id: str) -> dict[str, Any]:
    """Agent czatu (z ostatniej rozmowy albo pierwszy), liczba agentów do wyboru i czy właśnie pracuje.
    ``agent = None`` oznacza brak czatu w edytorze."""
    process = await processes.get_for(s, actor, process_id)
    found = await _offered(s, actor, process)
    ids = {a.id: a for a in found}
    last = await chat.latest_for_process(s, actor.user_id, process.id)
    here = last if last is not None and last.agent_id in ids else None
    busy = here is not None and bool(
        await s.scalar(
            select(
                exists().where(
                    runtime.AgentRun.conversation_id == here.id,
                    runtime.AgentRun.status.in_(runtime.ACTIVE),
                )
            )
        )
    )
    # bez rozmowy przy tym procesie: agent, z którym ta osoba ostatnio zmieniała inny proces
    chosen = here or await chat.latest_for_process(s, actor.user_id, None)
    agent = ids.get(chosen.agent_id) if chosen is not None else None
    if agent is None and found:
        agent = found[0]
    return {"agent": _agent_out(agent) if agent else None, "total": len(found), "busy": busy}


async def open_conversation(
    s: AsyncSession, actor: identity.Principal, process_id: str, agent_id: str, *, fresh: bool
) -> chat.Conversation:
    """Ostatnia rozmowa tej osoby z agentem o tym procesie albo nowa (``fresh`` = zawsze nowa)."""
    process = await processes.get_for(s, actor, process_id, edit=True)
    agent = await agents.get_for(s, actor, agent_id)
    if not await _capable(s, agent):
        raise DomainError(
            "builder.not_guide",
            "Ten agent nie potrafi zmieniać procesów. Dodaj mu skille ze wszystkimi zakresami budowania w XBPM.",
            status_code=422,
        )
    conv = None if fresh else await chat.latest_for_process(s, actor.user_id, process.id, agent.id)
    return conv or await chat.create_for_process(s, actor, agent.id, process.id, process.name)
