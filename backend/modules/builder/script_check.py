# SPDX-License-Identifier: LicenseRef-ABPM
"""Narzędzie Budowniczego: sprawdzenie i próba kodu kroku „Skrypt” przed zapisem do procesu."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core import script
from app.core.errors import DomainError
from modules import identity, mcp_gateway
from modules.builder.helpers import actor_for, explain

SCRIPT_TOOL = "builder_check_script"


def script_tool(sessionmaker: async_sessionmaker[AsyncSession]) -> mcp_gateway.BuiltinTool:
    async def check(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        async with sessionmaker() as s:
            await actor_for(s, grant, identity.Permission.PROCESS_MANAGE)
        code = str(args.get("script") or "")
        data = args.get("data")
        try:
            out: dict[str, Any] = {"problems": await script.check_script(code)}
            broken = any(p["severity"] == "error" for p in out["problems"])
            if isinstance(data, dict) and not broken:
                out["result"] = await script.run_script(code, data)
        except DomainError as exc:
            raise explain(exc) from None
        return out

    return mcp_gateway.BuiltinTool(
        name=SCRIPT_TOOL,
        description=(
            "Sprawdza kod kroku „Skrypt” (Starlark): błędy składni i nieznane nazwy z numerem linii. "
            "Z polem data dodatkowo uruchamia main(data) i zwraca wynik. Nic nie zapisuje."
        ),
        input_schema={
            "type": "object",
            "properties": {"script": {"type": "string"}, "data": {"type": "object"}},
            "required": ["script"],
        },
        handler=check,
        read_only=True,
    )
