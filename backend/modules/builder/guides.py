# SPDX-License-Identifier: LicenseRef-ABPM
"""Narzędzia Budowniczego do przewodników (A31). Należą do zakresu „guides” (dla zgodności także „processes”)."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import DomainError
from modules import guides, identity, mcp_gateway
from modules.builder.helpers import actor_for, audit_write, ensure_quota, explain, link_for, parse
from modules.guides import service as guide_service

MAX_LIMIT = 50
GUIDE_TOOLS = (
    "builder_list_guides",
    "builder_get_guide",
    "builder_create_guide",
    "builder_update_guide",
)
PERMISSION = identity.Permission.GUIDE_MANAGE
_ID = {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]}
_SPEC = {
    "type": "object",
    "description": "pełna definicja przewodnika, zob. builder_get_schema(guide)",
}


def _id(args: dict[str, Any]) -> str:
    value = args.get("id")
    if not isinstance(value, str) or not value:
        raise DomainError("builder.bad_args", "Podaj id przewodnika (tekst).")
    return value


def guide_tools(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> dict[str, mcp_gateway.BuiltinTool]:
    async def list_guides(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        try:
            limit = max(1, min(int(args.get("limit", 20)), MAX_LIMIT))
            offset = max(0, int(args.get("offset", 0)))
        except (TypeError, ValueError):
            raise DomainError("builder.bad_args", "limit i offset muszą być liczbami.") from None
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, PERMISSION)
            items, total = await guides.search(
                s, actor, q=str(args.get("q", "")), limit=limit, offset=offset
            )
        return {
            "items": items,
            "total": total,
            "offset": offset,
            "has_more": offset + len(items) < total,
        }

    async def get_guide(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        guide_id = _id(args)
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, PERMISSION)
            return await guide_service.to_dict(s, await guides.get(s, actor, guide_id), actor)

    async def save(grant: mcp_gateway.Grant, args: dict[str, Any], guide_id: str | None) -> Any:
        spec = parse(guides.GuideSpec, args.get("spec"), "przewodnik")
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, PERMISSION)
            await ensure_quota(s, grant)
            try:
                item = (
                    await guide_service.update(s, actor, guide_id, spec)
                    if guide_id
                    else await guides.create(s, actor, spec)
                )
            except DomainError as exc:
                await s.rollback()
                raise explain(exc) from None
            verb = "update" if guide_id else "create"
            audit_write(s, grant, f"builder.guide.{verb}", "guide", item.id)
            await s.commit()
            return {
                "id": item.id,
                "link": link_for("guide", item.id),
                "name": item.name,
                "visibility": item.visibility,
                "steps": len(item.steps),
            }

    async def create_guide(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        return await save(grant, args, None)

    async def update_guide(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        return await save(grant, args, _id(args))

    listing = {
        "type": "object",
        "properties": {
            "q": {"type": "string", "description": "fragment nazwy"},
            "limit": {"type": "integer", "minimum": 1, "maximum": MAX_LIMIT},
            "offset": {"type": "integer", "minimum": 0},
        },
    }
    return {
        t.name: t
        for t in (
            mcp_gateway.BuiltinTool(
                name="builder_list_guides",
                description="Lista przewodników po aplikacji (kroki Utwórz, Zweryfikuj, Rozmawiaj).",
                input_schema=listing,
                handler=list_guides,
                read_only=True,
            ),
            mcp_gateway.BuiltinTool(
                name="builder_get_guide",
                description="Przewodnik z krokami.",
                input_schema=_ID,
                handler=get_guide,
                read_only=True,
            ),
            mcp_gateway.BuiltinTool(
                name="builder_create_guide",
                description=(
                    "Tworzy przewodnik: listę kroków, które użytkownik wykonuje w aplikacji. Domyślnie prywatny. "
                    "Wywołaj najpierw builder_get_schema(guide)."
                ),
                input_schema={
                    "type": "object",
                    "properties": {"spec": _SPEC},
                    "required": ["spec"],
                },
                handler=create_guide,
            ),
            mcp_gateway.BuiltinTool(
                name="builder_update_guide",
                description="Zmienia przewodnik po id (pełna definicja, kroki w całości).",
                input_schema={
                    "type": "object",
                    "properties": {"id": {"type": "string"}, "spec": _SPEC},
                    "required": ["id", "spec"],
                },
                handler=update_guide,
            ),
        )
    }
