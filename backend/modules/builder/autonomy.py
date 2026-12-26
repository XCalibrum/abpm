# SPDX-License-Identifier: LicenseRef-ABPM
"""Narzędzie Budowniczego: raport zgodności przewidywań z decyzjami ludzi (tylko odczyt, tylko liczby zbiorcze)."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import DomainError
from modules import autonomy, identity, mcp_gateway
from modules.builder.helpers import actor_for, explain

AUTONOMY_TOOL = "builder_get_autonomy_report"


def autonomy_tool(sessionmaker: async_sessionmaker[AsyncSession]) -> mcp_gateway.BuiltinTool:
    async def read(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        target = args.get("target", autonomy.DEFAULT_TARGET)
        if target not in autonomy.TARGETS:
            raise DomainError("builder.invalid", "target musi mieć wartość 0.9, 0.95 albo 0.99.")
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, identity.Permission.PROCESS_MANAGE)
            try:
                return await autonomy.report(
                    s, actor, str(args.get("process_id") or ""), target=float(target)
                )
            except DomainError as exc:
                raise explain(exc) from None

    return mcp_gateway.BuiltinTool(
        name=AUTONOMY_TOOL,
        description=(
            "Raport, które akceptacje w procesie są przewidywalne: live (przewidywania zapisane przed decyzją) i replay "
            "(ta sama metoda policzona wstecz na historii). Zgodność ma dolną granicę ufności (lower) i porównanie "
            "z „zawsze najczęstsza decyzja” (baseline). Puste wartości i verdict few znaczą za mało danych, wtedy nie "
            "podawaj procentu. Raport niczego nie zmienia w procesie i nie mówi nic o zadaniach, które jeszcze czekają."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "process_id": {"type": "string"},
                "target": {
                    "type": "number",
                    "enum": list(autonomy.TARGETS),
                    "description": "Próg dolnej granicy zgodności, domyślnie 0.9",
                },
            },
            "required": ["process_id"],
        },
        handler=read,
    )
