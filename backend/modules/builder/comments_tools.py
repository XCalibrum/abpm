# SPDX-License-Identifier: LicenseRef-ABPM
"""Narzędzia Budowniczego do komentarzy elementów (A32): odczyt i dodanie komentarza w imieniu użytkownika."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import DomainError
from modules import comments, identity, mcp_gateway, sharing
from modules.builder.helpers import actor_for, audit_write, ensure_quota, explain

LIST_COMMENTS_TOOL = "builder_list_comments"
ADD_COMMENT_TOOL = "builder_add_comment"
COMMENT_TOOLS = (LIST_COMMENTS_TOOL, ADD_COMMENT_TOOL)

_PROPS: dict[str, Any] = {
    "kind": {"type": "string", "enum": list(sharing.KINDS)},
    "id": {"type": "string"},
}
_SCHEMA: dict[str, Any] = {"type": "object", "properties": _PROPS, "required": ["kind", "id"]}


def _target(args: dict[str, Any]) -> tuple[str, str]:
    kind, item_id = str(args.get("kind") or ""), str(args.get("id") or "")
    if kind not in sharing.KINDS or not item_id:
        raise DomainError("builder.bad_args", f"Podaj kind ({', '.join(sharing.KINDS)}) i id.")
    return kind, item_id


def comment_tools(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> dict[str, mcp_gateway.BuiltinTool]:
    async def list_comments(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        kind, item_id = _target(args)
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, identity.Permission.AGENT_RUN)
            try:
                await sharing.ensure_view(s, actor, kind, item_id)
            except DomainError as exc:
                raise explain(exc) from None
            return {"comments": await comments.list_comments(s, actor, kind, item_id)}

    async def add_comment(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        kind, item_id = _target(args)
        body = str(args.get("body") or "")
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, identity.Permission.AGENT_RUN)
            await ensure_quota(s, grant)
            try:
                await sharing.ensure_view(s, actor, kind, item_id)
                made = await comments.add(s, actor, kind, item_id, body)
            except DomainError as exc:
                raise explain(exc) from None
            audit_write(s, grant, f"builder.{kind}.comment", kind, item_id)
            await s.commit()
            return made

    return {
        LIST_COMMENTS_TOOL: mcp_gateway.BuiltinTool(
            name=LIST_COMMENTS_TOOL,
            description="Zwraca komentarze elementu (autor, treść jako prosty HTML, daty). Widzi je każdy, kto ma dostęp do elementu.",
            input_schema=_SCHEMA,
            handler=list_comments,
        ),
        ADD_COMMENT_TOOL: mcp_gateway.BuiltinTool(
            name=ADD_COMMENT_TOOL,
            description=(
                "Dodaje komentarz do elementu w imieniu użytkownika. Treść to prosty HTML (p, b, i, u, s, ul, ol, li, a). "
                "Dodawaj tylko na prośbę użytkownika. Komentarze usuwa i zmienia tylko ich autor w UI."
            ),
            input_schema={
                "type": "object",
                "properties": {**_PROPS, "body": {"type": "string"}},
                "required": ["kind", "id", "body"],
            },
            handler=add_comment,
        ),
    }
