# SPDX-License-Identifier: LicenseRef-ABPM
"""Czat na ekranie: kto może odpowiadać, rozmowa z panelu, wiadomość ze stanem ekranu i działania w karcie."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import utcnow
from app.core.errors import Conflict, DomainError, NotFound
from app.core.taint import OWN_DATA, Mark
from modules import agents, chat, objects, runtime
from modules.identity import Permission, Principal, new_id
from modules.view_assistant import data
from modules.view_assistant.models import ViewAction, ViewChat, ViewMessage
from modules.view_assistant.screen import RECORD_KINDS, Screen, sanitize

#: grupa narzędzi wbudowanych skilla („Obsługa ekranu”)
GROUP = "view"
#: działanie na ekranie, którego karta nie odebrała, po tym czasie nie jest już wykonywane
ACTION_TTL = timedelta(minutes=2)
MAX_CHANGES_SHOWN = 50


# ------------------------------------------------------------------ kto odpowiada


async def _view_skills(s: AsyncSession) -> set[str]:
    rows = await s.execute(select(agents.LibrarySkill.id, agents.LibrarySkill.builtin_tools))
    return {sid for sid, tools in rows if GROUP in (tools or [])}


async def has_view(s: AsyncSession, spec: dict[str, Any]) -> bool:
    return bool(set(spec.get("skills") or []) & await _view_skills(s))


async def agent_page(
    s: AsyncSession,
    actor: Principal,
    *,
    q: str = "",
    ids: str = "",
    limit: int = 20,
    offset: int = 0,
) -> dict[str, Any]:
    """Agenci dostępni tej osobie, którzy na ekranie potrafią coś zrobić."""
    skills = await _view_skills(s)
    found = (
        [a for a in await agents.list_agents(s, actor) if set(a.spec.get("skills") or []) & skills]
        if skills
        else []
    )
    if ids:
        wanted = set(ids.split(","))
        found = [a for a in found if a.id in wanted]
    if needle := q.strip().lower():
        found = [a for a in found if needle in a.name.lower()]
    items = [
        {
            "agent_id": a.id,
            "name": a.name,
            "color": agents.AgentSpec.model_validate(a.spec).avatar.color,
        }
        for a in found[offset : offset + limit]
    ]
    return {"items": items, "total": len(found)}


async def usable_agent(s: AsyncSession, actor: Principal, agent_id: str) -> agents.Agent:
    """Agent, którego ta osoba widzi i który ma „Obsługę ekranu”. Sprawdzane przy każdej wiadomości."""
    agent = await agents.get_for(s, actor, agent_id)
    if not await has_view(s, agent.spec):
        raise DomainError(
            "view_assistant.no_view",
            "Ten agent nie ma „Obsługi ekranu”. Wybierz innego agenta albo dodaj mu skill z tą grupą.",
            status_code=409,
        )
    return agent


# ------------------------------------------------------------------ rozmowa i wiadomość


async def open_conversation(
    s: AsyncSession, actor: Principal, agent_id: str, *, fresh: bool = False
) -> chat.Conversation:
    """Bieżąca rozmowa tej osoby z agentem z panelu (ta sama na każdym ekranie) albo nowa."""
    await usable_agent(s, actor, agent_id)
    if not fresh:
        found = await s.scalar(
            select(chat.Conversation)
            .join(ViewChat, ViewChat.conversation_id == chat.Conversation.id)
            .where(
                chat.Conversation.owner_id == actor.user_id,
                chat.Conversation.agent_id == agent_id,
            )
            .order_by(chat.Conversation.updated_at.desc())
            .limit(1)
        )
        if found is not None:
            return found
    conv = await chat.create(s, actor, agent_id, None)
    s.add(ViewChat(conversation_id=conv.id))
    await s.flush()
    return conv


async def own_conversation(s: AsyncSession, actor: Principal, conv_id: str) -> chat.Conversation:
    conv = await chat.get_own(s, actor, conv_id)
    if await s.get(ViewChat, conv.id) is None:
        raise NotFound("rozmowa", conv_id)
    return conv


async def send(
    s: AsyncSession,
    runs: runtime.RunManager,
    actor: Principal,
    conv: chat.Conversation,
    text: str,
    tab: str,
    screen: Screen,
) -> runtime.AgentRun:
    await usable_agent(s, actor, conv.agent_id)
    seen = await sanitize(s, screen)
    mark = await limit(s, actor, seen)
    row = ViewMessage(
        id=new_id(),
        conversation_id=conv.id,
        user_id=actor.user_id,
        tab=tab,
        origin=seen,
        screen=seen,
    )
    s.add(row)
    return await chat.send(s, runs, actor, conv, text, [], context_ref=row.id, extra_taint=mark)


async def limit(s: AsyncSession, actor: Principal, seen: dict[str, Any]) -> Mark | None:
    """Przycina ekran do praw człowieka i zwraca pochodzenie danych, które ekran niesie do agenta. Dla każdego ekranu,
    który trafia do agenta: z wiadomości i po przejściu przez ``view_open``."""
    if seen["kind"] == "list":
        # nazwy z listy to dane firmy widziane przez człowieka
        return OWN_DATA if seen["state"].get("items") else None
    if seen["kind"] not in RECORD_KINDS:
        return None
    if not actor.can(Permission.RECORD_VIEW):
        seen.update(state={}, selected=[])
    ids = [x for x in [seen["record_id"], *seen["selected"]] if x]
    return await objects.records.origin(s, ids) if ids else None


async def message_of_run(s: AsyncSession, run_id: str | None) -> ViewMessage | None:
    """Wiadomość z panelu, z której powstał przebieg. Inne przebiegi (proces, delegacja, zwykły czat) nie mają
    ekranu, więc nie dostają narzędzi ``view_*``."""
    run = await s.get(runtime.AgentRun, run_id, populate_existing=True) if run_id else None
    if run is None or run.kind != "chat" or run.parent_run_id or not run.context_ref:
        return None
    msg = await s.get(ViewMessage, run.context_ref, populate_existing=True)
    if msg is None or msg.conversation_id != run.conversation_id or msg.user_id != run.owner_id:
        return None
    return msg


# ------------------------------------------------------------------ działania w karcie i zmiany


async def actions(
    s: AsyncSession, actor: Principal, conv: chat.Conversation, tab: str
) -> dict[str, Any]:
    """Działania czekające na tę kartę i zmiany danych wykonane w rozmowie."""
    pending = await s.scalars(
        select(ViewAction)
        .where(
            ViewAction.conversation_id == conv.id,
            ViewAction.user_id == actor.user_id,
            ViewAction.type == "screen",
            ViewAction.status == "pending",
            ViewAction.tab == tab,
            ViewAction.created_at > utcnow() - ACTION_TTL,
        )
        .order_by(ViewAction.created_at)
    )
    changes = await s.scalars(
        select(ViewAction)
        .where(
            ViewAction.conversation_id == conv.id,
            ViewAction.user_id == actor.user_id,
            ViewAction.type == "change",
        )
        .order_by(ViewAction.created_at.desc(), ViewAction.id)
        .limit(MAX_CHANGES_SHOWN)
    )
    return {
        "pending": [{"id": a.id, "op": a.op, **a.payload} for a in pending],
        "changes": [data.change_view(a) for a in changes],
    }


async def _own_action(s: AsyncSession, actor: Principal, action_id: str) -> ViewAction:
    row = await s.get(ViewAction, action_id)
    if row is None or row.user_id != actor.user_id:
        raise NotFound("działanie", action_id)
    return row


async def report(
    s: AsyncSession,
    actor: Principal,
    action_id: str,
    tab: str,
    *,
    ok: bool,
    message: str,
    screen: Screen | None,
) -> None:
    """Wynik z karty przeglądarki. Przyjmowany raz i tylko od karty, która wysłała wiadomość."""
    row = await _own_action(s, actor, action_id)
    if row.type != "screen" or row.tab != tab:
        raise NotFound("działanie", action_id)
    result: dict[str, Any] = {"message": message}
    if screen is not None:
        result["screen"] = await sanitize(s, screen)
    done = await s.execute(
        update(ViewAction)
        .where(ViewAction.id == row.id, ViewAction.status == "pending")
        .values(status="done" if ok else "failed", result=result)
        .returning(ViewAction.id)
    )
    if done.first() is None:
        raise Conflict("view_assistant.expired", "To działanie już wygasło.")


async def undo(s: AsyncSession, actor: Principal, action_id: str) -> dict[str, Any]:
    row = await _own_action(s, actor, action_id)
    if row.type != "change":
        raise NotFound("działanie", action_id)
    await data.undo(s, actor, row)
    return data.change_view(row)
