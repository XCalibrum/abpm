# SPDX-License-Identifier: LicenseRef-ABPM
"""Zakres „pages”: narzędzia Budowniczego do stron (A23). Tworzenie i zmiana, bez usuwania i bez udostępniania."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import DomainError
from modules import identity, mcp_gateway, pages
from modules.builder.helpers import actor_for, audit_write, ensure_quota, explain, link_for, parse

MAX_LIMIT = 50
PAGE_TOOLS = (
    "builder_list_pages",
    "builder_get_page",
    "builder_create_page",
    "builder_update_page",
    "builder_publish_page",
)
PERMISSION = identity.Permission.OBJECT_MANAGE
_ID = {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]}
_SPEC = {"type": "object", "description": "pełna definicja strony, zob. builder_get_schema(page)"}


def _id(args: dict[str, Any]) -> str:
    value = args.get("id")
    if not isinstance(value, str) or not value:
        raise DomainError("builder.bad_args", "Podaj id strony (tekst).")
    return value


def page_tools(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> dict[str, mcp_gateway.BuiltinTool]:
    async def list_pages(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        try:
            limit = max(1, min(int(args.get("limit", 20)), MAX_LIMIT))
            offset = max(0, int(args.get("offset", 0)))
        except (TypeError, ValueError):
            raise DomainError("builder.bad_args", "limit i offset muszą być liczbami.") from None
        async with sessionmaker() as s:
            await actor_for(s, grant, PERMISSION)
            rows, total = await pages.search(s, str(args.get("q", "")), limit, offset)
            items = [pages.summary(r) for r in rows]
        return {
            "items": items,
            "total": total,
            "offset": offset,
            "has_more": offset + len(items) < total,
        }

    async def get_page(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        page_id = _id(args)
        async with sessionmaker() as s:
            await actor_for(s, grant, PERMISSION)
            return pages.to_dict(await pages.get(s, page_id))

    async def save(grant: mcp_gateway.Grant, args: dict[str, Any], page_id: str | None) -> Any:
        spec = parse(pages.PageSpec, args.get("spec"), "strona")
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, PERMISSION)
            await ensure_quota(s, grant)
            try:
                page = (
                    await pages.update(s, actor, page_id, spec)
                    if page_id
                    else await pages.create(s, actor, spec)
                )
            except DomainError as exc:
                await s.rollback()
                raise explain(exc) from None
            audit_write(
                s, grant, f"builder.page.{'update' if page_id else 'create'}", "page", page.id
            )
            await s.commit()
            return {
                "id": page.id,
                "link": link_for("page", page.id),
                "name": page.name,
                "published_version": page.published_version,
                "has_unpublished_changes": pages.to_dict(page)["has_unpublished_changes"],
                "components": [c["id"] for c in page.components],
            }

    async def create_page(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        return await save(grant, args, None)

    async def update_page(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        return await save(grant, args, _id(args))

    async def publish_page(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        page_id = _id(args)
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, PERMISSION)
            await ensure_quota(s, grant)
            try:
                page = await pages.publish(s, actor, page_id, str(args.get("note", "")))
            except DomainError as exc:
                await s.rollback()
                raise explain(exc) from None
            audit_write(s, grant, "builder.page.publish", "page", page.id)
            await s.commit()
            return {
                "id": page.id,
                "link": link_for("page", page.id),
                "published_version": page.published_version,
            }

    page = {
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
                name="builder_list_pages",
                description="Lista stron z liczbą komponentów.",
                input_schema=page,
                handler=list_pages,
                read_only=True,
            ),
            mcp_gateway.BuiltinTool(
                name="builder_get_page",
                description="Strona z komponentami (pełna definicja).",
                input_schema=_ID,
                handler=get_page,
                read_only=True,
            ),
            mcp_gateway.BuiltinTool(
                name="builder_create_page",
                description=(
                    "Tworzy stronę jako SZKIC z pełnej definicji (nazwa, komponenty: table, kpi, chart, record, filter, "
                    "markdown, image, clock, timeline, chat, form, button, gallery, calendar, kanban). Przycisk (button) otwiera stronę, adres http(s) albo "
                    "uruchamia proces, tabela, oś czasu, karta rekordu i wartości mogą otwierać podstronę (open_page_id), "
                    "a parent_id robi z niej podstronę. Wywołaj najpierw builder_get_schema(page). Udostępnia człowiek w UI."
                ),
                input_schema={
                    "type": "object",
                    "properties": {"spec": _SPEC},
                    "required": ["spec"],
                },
                handler=create_page,
            ),
            mcp_gateway.BuiltinTool(
                name="builder_publish_page",
                description=(
                    "Publikuje szkic strony, aby widzieli ją oglądający. Po utworzeniu strony zapytaj "
                    "użytkownika, czy opublikować, chyba że kazał to zrobić."
                ),
                input_schema={
                    "type": "object",
                    "properties": {"id": {"type": "string"}, "note": {"type": "string"}},
                    "required": ["id"],
                },
                handler=publish_page,
            ),
            mcp_gateway.BuiltinTool(
                name="builder_update_page",
                description="Zapisuje SZKIC strony po id (pełna definicja). Oglądający widzą wersję opublikowaną.",
                input_schema={
                    "type": "object",
                    "properties": {"id": {"type": "string"}, "spec": _SPEC},
                    "required": ["id", "spec"],
                },
                handler=update_page,
            ),
        )
    }
