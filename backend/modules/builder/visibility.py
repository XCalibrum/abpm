# SPDX-License-Identifier: LicenseRef-ABPM
"""Narzędzie Budowniczego: widoczność zasobu (prywatny albo publiczny). Poświadczeń agent nie udostępnia."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import DomainError
from modules import agents, identity, mcp_gateway, services, triggers
from modules.builder import session
from modules.builder.helpers import actor_for, audit_write, ensure_quota, explain, link_for

VISIBILITY_TOOL = "builder_set_visibility"

_P = identity.Permission
#: rodzaj → (model, uprawnienie do jego zmiany)
KINDS: dict[str, tuple[Any, identity.Permission]] = {
    "service": (services.Service, _P.SERVICE_MANAGE),
    "mcp": (mcp_gateway.McpServer, _P.MCP_MANAGE),
    "trigger": (triggers.TriggerService, _P.SERVICE_MANAGE),
    "knowledge": (agents.LibraryKnowledge, _P.SKILL_MANAGE),
    "skill": (agents.LibrarySkill, _P.SKILL_MANAGE),
}


def visibility_tool(sessionmaker: async_sessionmaker[AsyncSession]) -> mcp_gateway.BuiltinTool:
    async def set_visibility(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        kind, item_id = str(args.get("kind") or ""), str(args.get("id") or "")
        visibility = args.get("visibility")
        if kind not in KINDS or not item_id or visibility not in ("private", "public"):
            raise DomainError(
                "builder.bad_args",
                f"Podaj kind ({', '.join(KINDS)}), id i visibility (private albo public).",
            )
        model, permission = KINDS[kind]
        link = link_for(kind, item_id)
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, permission)
            await session.require_owned(s, grant, kind, item_id, link)
            await ensure_quota(s, grant)
            row = await s.get(model, item_id)
            if row is None:
                raise DomainError("builder.not_found", "Nie ma takiego elementu.")
            try:
                identity.access.ensure_edit(actor, row, kind)
            except DomainError as exc:
                raise explain(exc) from None
            row.visibility = visibility
            audit_write(s, grant, f"builder.{kind}.visibility", kind, item_id, to=visibility)
            await s.commit()
            return {"kind": kind, "id": item_id, "visibility": visibility, "link": link}

    return mcp_gateway.BuiltinTool(
        name=VISIBILITY_TOOL,
        description=(
            "Ustawia widoczność: private (widzi i używa tylko właściciel) albo public (widzą i używają wszyscy, "
            "zmienia właściciel). Nowe elementy są prywatne. Publikuj tylko, gdy użytkownik o to prosi. "
            "Widoczność poświadczeń zmienia człowiek w UI."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": list(KINDS)},
                "id": {"type": "string"},
                "visibility": {"type": "string", "enum": ["private", "public"]},
            },
            "required": ["kind", "id", "visibility"],
        },
        handler=set_visibility,
    )
