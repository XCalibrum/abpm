# SPDX-License-Identifier: LicenseRef-ABPM
"""Narzędzie Budowniczego: programy kompilatora dla kroków procesu (tylko odczyt)."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import DomainError
from modules import compiler, identity, mcp_gateway
from modules.builder.helpers import actor_for, explain

COMPILER_TOOL = "builder_get_step_programs"


def compiler_tool(sessionmaker: async_sessionmaker[AsyncSession]) -> mcp_gateway.BuiltinTool:
    async def read(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, identity.Permission.PROCESS_MANAGE)
            try:
                return await compiler.report(s, actor, str(args.get("process_id") or ""))
            except DomainError as exc:
                raise explain(exc) from None

    return mcp_gateway.BuiltinTool(
        name=COMPILER_TOOL,
        description=(
            "Programy kompilatora dla kroków procesu. Liczą w cieniu obok agenta. Zamiast agenta działają tylko te, które włączył człowiek (pole active). "
            "Pokazuje ślady (traces), stan programu (shadow, broken, rejected) i wyniki cienia: match, mismatch, "
            "guard (sprawa spoza zakresu), error. Włącza się to w Ustawieniach, zakładka Optymalizacja."
        ),
        input_schema={
            "type": "object",
            "properties": {"process_id": {"type": "string"}},
            "required": ["process_id"],
        },
        handler=read,
    )
