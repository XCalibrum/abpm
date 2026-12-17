# SPDX-License-Identifier: LicenseRef-ABPM
"""Narzędzia Budowniczego do paczek współdzielenia (A24). Zakres „packages”.

Agent składa paczkę z elementów, które widzi i może eksportować człowiek z przepustki (uprawnienia rodzaju
sprawdza moduł transfer). Importu paczek agent nie wykonuje: to decyzja człowieka w UI.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import DomainError
from modules import identity, mcp_gateway
from modules.builder.helpers import actor_for, audit_write, ensure_quota, explain
from modules.transfer import KINDS, packages

MAX_LIMIT = 50
PACKAGE_TOOLS = (
    "builder_list_package_items",
    "builder_list_packages",
    "builder_create_package",
)
#: kto może nadać zakres; uprawnienia do samych elementów paczki sprawdza moduł transfer przy każdym rodzaju
PERMISSION = identity.Permission.AGENT_MANAGE


def _page(args: dict[str, Any]) -> tuple[int, int]:
    try:
        return (
            max(1, min(int(args.get("limit", 20)), MAX_LIMIT)),
            max(0, int(args.get("offset", 0))),
        )
    except (TypeError, ValueError):
        raise DomainError("builder.bad_args", "limit i offset muszą być liczbami.") from None


def package_tools(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> dict[str, mcp_gateway.BuiltinTool]:
    async def list_items(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        kind = str(args.get("kind", ""))
        limit, offset = _page(args)
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, PERMISSION)
            try:
                found = await packages.list_items(
                    s, actor, kind, str(args.get("q", ""))[:100], limit, offset
                )
            except DomainError as exc:
                raise explain(exc) from None
        return {
            **found,
            "offset": offset,
            "has_more": offset + len(found["items"]) < found["total"],
        }

    async def list_packages(grant: mcp_gateway.Grant, _args: dict[str, Any]) -> Any:
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, PERMISSION)
            return {
                "items": [packages.to_summary(x) for x in await packages.list_packages(s, actor)]
            }

    async def create_package(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        raw = args.get("items")
        if not isinstance(raw, list) or not all(
            isinstance(x, dict) and isinstance(x.get("kind"), str) and isinstance(x.get("id"), str)
            for x in raw
        ):
            raise DomainError("builder.bad_args", "items to lista obiektów {kind, id}.")
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, PERMISSION)
            await ensure_quota(s, grant)
            try:
                pkg, external = await packages.create(
                    s,
                    actor,
                    str(args.get("name", "")),
                    str(args.get("description", "")),
                    [{"kind": x["kind"], "id": x["id"]} for x in raw],
                    bool(args.get("with_dependencies", True)),
                )
            except DomainError as exc:
                await s.rollback()
                raise explain(exc) from None
            audit_write(s, grant, "builder.package.create", "package", pkg.id)
            await s.commit()
            return {
                **packages.to_summary(pkg),
                "external": external,
                "link": f"/config/sharing/{pkg.id}",
            }

    kinds = {"type": "string", "enum": list(KINDS)}
    return {
        t.name: t
        for t in (
            mcp_gateway.BuiltinTool(
                name="builder_list_package_items",
                description=(
                    "Elementy jednego rodzaju, które można włożyć do paczki (z szukaniem i stronami). "
                    "Zwraca id do builder_create_package."
                ),
                input_schema={
                    "type": "object",
                    "properties": {
                        "kind": kinds,
                        "q": {"type": "string", "description": "fragment nazwy"},
                        "limit": {"type": "integer", "minimum": 1, "maximum": MAX_LIMIT},
                        "offset": {"type": "integer", "minimum": 0},
                    },
                    "required": ["kind"],
                },
                handler=list_items,
                read_only=True,
            ),
            mcp_gateway.BuiltinTool(
                name="builder_list_packages",
                description="Paczki współdzielenia zapisane w systemie (nazwa, opis, lista elementów).",
                input_schema={"type": "object", "properties": {}},
                handler=list_packages,
                read_only=True,
            ),
            mcp_gateway.BuiltinTool(
                name="builder_create_package",
                description=(
                    "Tworzy paczkę współdzielenia z wybranych elementów (skille, agenci, procesy, usługi, obiekty, "
                    "strony, wyzwalacze typu harmonogram i webhook (po imporcie wyłączone), przewodniki i inne). Domyślnie dokłada wszystko, na co wskazują (with_dependencies). W odpowiedzi "
                    "external to zależności, których nie da się spakować i trzeba je mieć po stronie docelowej. "
                    "Pobranie i import paczki robi człowiek w UI."
                ),
                input_schema={
                    "type": "object",
                    "properties": {
                        "name": {"type": "string"},
                        "description": {"type": "string"},
                        "items": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {"kind": kinds, "id": {"type": "string"}},
                                "required": ["kind", "id"],
                            },
                        },
                        "with_dependencies": {"type": "boolean"},
                    },
                    "required": ["name", "items"],
                },
                handler=create_package,
            ),
        )
    }
