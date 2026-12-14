# SPDX-License-Identifier: LicenseRef-ABPM
"""Narzędzia Budowniczego do biblioteki formularzy (A29). Należą do zakresu „processes”."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import DomainError
from modules import form_library, identity, mcp_gateway
from modules.builder.helpers import actor_for, audit_write, ensure_quota, explain, link_for, parse

MAX_LIMIT = 50
FORM_TEMPLATE_TOOLS = (
    "builder_list_form_templates",
    "builder_get_form_template",
    "builder_create_form_template",
    "builder_update_form_template",
)
PERMISSION = identity.Permission.PROCESS_MANAGE
_ID = {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]}
_SPEC = {
    "type": "object",
    "description": "pełna definicja szablonu, zob. builder_get_schema(form_template)",
}


def _id(args: dict[str, Any]) -> str:
    value = args.get("id")
    if not isinstance(value, str) or not value:
        raise DomainError("builder.bad_args", "Podaj id szablonu (tekst).")
    return value


def form_template_tools(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> dict[str, mcp_gateway.BuiltinTool]:
    async def list_templates(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        try:
            limit = max(1, min(int(args.get("limit", 20)), MAX_LIMIT))
            offset = max(0, int(args.get("offset", 0)))
        except (TypeError, ValueError):
            raise DomainError("builder.bad_args", "limit i offset muszą być liczbami.") from None
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, PERMISSION)
            items, total = await form_library.search(
                s, actor, q=str(args.get("q", "")), limit=limit, offset=offset
            )
        return {
            "items": items,
            "total": total,
            "offset": offset,
            "has_more": offset + len(items) < total,
        }

    async def get_template(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        template_id = _id(args)
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, PERMISSION)
            return form_library.to_dict(await form_library.get(s, actor, template_id), actor)

    async def save(grant: mcp_gateway.Grant, args: dict[str, Any], template_id: str | None) -> Any:
        spec = parse(form_library.TemplateSpec, args.get("spec"), "szablon formularza")
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, PERMISSION)
            await ensure_quota(s, grant)
            try:
                item = (
                    await form_library.update(s, actor, template_id, spec)
                    if template_id
                    else await form_library.create(s, actor, spec)
                )
            except DomainError as exc:
                await s.rollback()
                raise explain(exc) from None
            verb = "update" if template_id else "create"
            audit_write(s, grant, f"builder.form_template.{verb}", "form_template", item.id)
            await s.commit()
            return {
                "id": item.id,
                "link": link_for("form_template", item.id),
                "name": item.name,
                "visibility": item.visibility,
            }

    async def create_template(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        return await save(grant, args, None)

    async def update_template(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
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
                name="builder_list_form_templates",
                description="Lista szablonów formularzy (szablon to formularz z danymi).",
                input_schema=listing,
                handler=list_templates,
                read_only=True,
            ),
            mcp_gateway.BuiltinTool(
                name="builder_get_form_template",
                description="Szablon formularza: pola i dane.",
                input_schema=_ID,
                handler=get_template,
                read_only=True,
            ),
            mcp_gateway.BuiltinTool(
                name="builder_create_form_template",
                description=(
                    "Tworzy szablon formularza (nazwa, formularz, dane). Domyślnie prywatny. Wywołaj najpierw "
                    "builder_get_schema(form_template)."
                ),
                input_schema={
                    "type": "object",
                    "properties": {"spec": _SPEC},
                    "required": ["spec"],
                },
                handler=create_template,
            ),
            mcp_gateway.BuiltinTool(
                name="builder_update_form_template",
                description="Zmienia szablon formularza po id (pełna definicja).",
                input_schema={
                    "type": "object",
                    "properties": {"id": {"type": "string"}, "spec": _SPEC},
                    "required": ["id", "spec"],
                },
                handler=update_template,
            ),
        )
    }
