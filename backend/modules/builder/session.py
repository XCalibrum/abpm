# SPDX-License-Identifier: LicenseRef-ABPM
"""Rejestr sesji przewodnika: co agent utworzył w danej rozmowie i co wolno mu zmieniać lub usuwać."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import utcnow
from app.core.errors import DomainError
from modules import chat, mcp_gateway, runtime
from modules.builder.models import BuilderSessionItem

#: obecność tego narzędzia w przepustce oznacza tryb przewodnika (wszystkie zakresy włączone)
SESSION_TOOL = "builder_session_list"


def is_guide_grant(grant: mcp_gateway.Grant) -> bool:
    return SESSION_TOOL in grant.builtins


async def conversation_for_run(s: AsyncSession, run_id: str | None) -> str | None:
    """Id rozmowy czatu, do której należy przebieg. Przebieg procesu lub bez rozmowy daje ``None``."""
    if not run_id:
        return None
    run = await s.get(runtime.AgentRun, run_id)
    if run is None or not run.conversation_id:
        return None
    return run.conversation_id if await s.get(chat.Conversation, run.conversation_id) else None


async def conversation_of(s: AsyncSession, grant: mcp_gateway.Grant) -> str | None:
    """Rozmowa przewodnika albo ``None``, gdy przepustka nie jest w trybie przewodnika."""
    if not is_guide_grant(grant):
        return None
    return await conversation_for_run(s, grant.run_id)


async def open_process(s: AsyncSession, grant: mcp_gateway.Grant) -> str | None:
    """Proces, przy którym toczy się rozmowa (czat w edytorze procesu), albo ``None``."""
    conversation_id = await conversation_of(s, grant)
    conv = await s.get(chat.Conversation, conversation_id) if conversation_id else None
    return conv.process_id if conv is not None else None


async def helper_page(s: AsyncSession, grant: mcp_gateway.Grant) -> str | None:
    """Strona, przy której toczy się rozmowa z pomocnikiem w edytorze strony, albo ``None``."""
    conversation_id = await conversation_of(s, grant)
    conv = await s.get(chat.Conversation, conversation_id) if conversation_id else None
    return conv.page_id if conv is not None and conv.page_component == chat.PAGE_HELPER else None


async def _live(
    s: AsyncSession, conversation_id: str, resource_type: str, resource_id: str
) -> BuilderSessionItem | None:
    return await s.scalar(
        select(BuilderSessionItem).where(
            BuilderSessionItem.conversation_id == conversation_id,
            BuilderSessionItem.resource_type == resource_type,
            BuilderSessionItem.resource_id == resource_id,
            BuilderSessionItem.deleted_at.is_(None),
        )
    )


async def register(
    s: AsyncSession,
    grant: mcp_gateway.Grant,
    resource_type: str,
    resource_id: str,
    title: str,
    link: str,
) -> None:
    """Zapisuje element jako utworzony w tej rozmowie (bez efektu poza trybem przewodnika)."""
    conversation_id = await conversation_of(s, grant)
    if conversation_id is None or await _live(s, conversation_id, resource_type, resource_id):
        return
    s.add(
        BuilderSessionItem(
            conversation_id=conversation_id,
            resource_type=resource_type,
            resource_id=resource_id,
            title=title[:200],
            link=link[:300],
        )
    )


async def owned(
    s: AsyncSession, grant: mcp_gateway.Grant, resource_type: str, resource_id: str
) -> bool:
    conversation_id = await conversation_of(s, grant)
    return conversation_id is not None and bool(
        await _live(s, conversation_id, resource_type, resource_id)
    )


def not_owned(resource_type: str, resource_id: str, link: str = "") -> DomainError:
    where = f" Zmień go ręcznie: {link}" if link else ""
    return DomainError(
        "builder.not_owned",
        f"Element ({resource_type} {resource_id}) nie powstał w tej rozmowie, więc nie możesz go zmieniać "
        f"ani usuwać.{where}",
    )


async def require_owned(
    s: AsyncSession,
    grant: mcp_gateway.Grant,
    resource_type: str,
    resource_id: str,
    link: str = "",
) -> None:
    """Strażnik własności. W rozmowie przewodnika element musi być w rejestrze tej rozmowy."""
    if await conversation_of(s, grant) is None:
        return  # poza rozmową przewodnika zachowanie bez zmian
    if not await owned(s, grant, resource_type, resource_id):
        raise not_owned(resource_type, resource_id, link)


async def list_items(
    s: AsyncSession, grant: mcp_gateway.Grant, *, include_deleted: bool = False
) -> list[dict[str, Any]]:
    conversation_id = await conversation_of(s, grant)
    return (
        await items_of(s, conversation_id, include_deleted=include_deleted)
        if conversation_id
        else []
    )


async def items_of(
    s: AsyncSession, conversation_id: str, *, include_deleted: bool = False
) -> list[dict[str, Any]]:
    stmt = (
        select(BuilderSessionItem)
        .where(BuilderSessionItem.conversation_id == conversation_id)
        .order_by(BuilderSessionItem.created_at, BuilderSessionItem.id)
    )
    if not include_deleted:
        stmt = stmt.where(BuilderSessionItem.deleted_at.is_(None))
    return [
        {
            "type": i.resource_type,
            "id": i.resource_id,
            "title": i.title,
            "link": i.link,
            "deleted": i.deleted_at is not None,
        }
        for i in await s.scalars(stmt)
    ]


async def mark_deleted(
    s: AsyncSession, grant: mcp_gateway.Grant, resource_type: str, resource_id: str
) -> None:
    conversation_id = await conversation_of(s, grant)
    if conversation_id is None:
        return
    item = await _live(s, conversation_id, resource_type, resource_id)
    if item is not None:
        item.deleted_at = utcnow()
