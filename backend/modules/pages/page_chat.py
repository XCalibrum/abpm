# SPDX-License-Identifier: LicenseRef-ABPM
"""Komponent „Chat z agentem”: rozmowa oglądającego z agentem osadzonym na stronie (A11).

Agenta wybiera edytor strony (musi go widzieć). Oglądający rozmawia z nim dzięki udostępnieniu strony, bez prawa
``agent.run`` i bez dostępu do agenta poza stroną. Rozmowa należy do oglądającego i jest związana z komponentem.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import DomainError, NotFound
from modules import agents, chat
from modules.identity import Principal
from modules.pages.spec import Component, PageSpec
from modules.runtime import ACTIVE, RunManager, to_dict

HISTORY = 20


def component(spec: PageSpec, component_id: str) -> Component:
    c = next((x for x in spec.components if x.id == component_id), None)
    if c is None or c.type != "chat":
        raise NotFound("komponent", component_id)
    return c


async def _agent(s: AsyncSession, c: Component) -> Any:
    try:
        return await agents.get(s, c.agent_id)
    except NotFound:
        raise DomainError(
            "pages.agent_missing",
            "Agent tego komponentu został usunięty. Zmień konfigurację strony.",
        ) from None


async def overview(
    s: AsyncSession, me: Principal, page_id: str, spec: PageSpec, component_id: str
) -> dict[str, Any]:
    """Agent (nazwa, kolor) i, gdy komponent pokazuje historię, wcześniejsze rozmowy oglądającego."""
    c = component(spec, component_id)
    agent = await _agent(s, c)
    rows = (
        await chat.list_for_page(s, me.user_id, page_id, c.id, agent.id, HISTORY)
        if c.show_history
        else []
    )
    look = agents.AgentSpec.model_validate(agent.spec).avatar
    return {
        "agent": {"id": agent.id, "name": agent.name, "color": look.color},
        "greeting": c.greeting,
        "conversations": [chat.to_dict_conv(x) for x in rows],
    }


async def _own(
    s: AsyncSession, me: Principal, page_id: str, c: Component, conv_id: str
) -> chat.Conversation:
    conv = await chat.get_own(s, me, conv_id)
    if conv.page_id != page_id or conv.page_component != c.id or conv.agent_id != c.agent_id:
        raise NotFound("rozmowa", conv_id)
    return conv


async def start(
    s: AsyncSession, me: Principal, page_id: str, spec: PageSpec, component_id: str
) -> dict[str, Any]:
    c = component(spec, component_id)
    agent = await _agent(s, c)
    conv = await chat.create_for_page(s, me, agent.id, page_id, c.id)
    return await chat.detail(s, conv)


async def open_conversation(
    s: AsyncSession, me: Principal, page_id: str, spec: PageSpec, component_id: str, conv_id: str
) -> dict[str, Any]:
    c = component(spec, component_id)
    return await chat.detail(s, await _own(s, me, page_id, c, conv_id))


async def send(
    s: AsyncSession,
    runs: RunManager,
    me: Principal,
    page_id: str,
    spec: PageSpec,
    component_id: str,
    conv_id: str,
    text: str,
) -> dict[str, Any]:
    c = component(spec, component_id)
    await _agent(s, c)
    conv = await _own(s, me, page_id, c, conv_id)
    run = await chat.send(s, runs, me, conv, text, [], via_page=True)
    return to_dict(run)


async def stop(
    s: AsyncSession,
    runs: RunManager,
    me: Principal,
    page_id: str,
    spec: PageSpec,
    component_id: str,
    conv_id: str,
) -> None:
    """Przerywa trwającą odpowiedź agenta w rozmowie oglądającego."""
    c = component(spec, component_id)
    conv = await _own(s, me, page_id, c, conv_id)
    active = [m for m in await chat.messages(s, conv.id) if m.status in ACTIVE]
    await s.commit()
    for run in active:
        await runs.cancel(run.id)
