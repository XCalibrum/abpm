# SPDX-License-Identifier: LicenseRef-ABPM
"""Narzędzia MCP ``cmd_<id>``: agent uruchamia komendę lokalną z listy administratora (Ustawienia → System).

Dostaje je agent, którego skill ma wpis ``cmd:<id>`` w narzędziach wbudowanych. Definicje komend są czytane
z bazy przy każdej przepustce, więc zmiana listy działa od razu, bez restartu. Agent podaje tylko wartości
zadeklarowanych parametrów, program i argumenty są stałe. Limit wywołań na przebieg i wpis w audycie
(id komendy, kod wyjścia, czas, bez treści wyniku).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Awaitable, Callable
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import DomainError
from modules import agents, audit, local_commands, mcp_gateway

MAX_PER_RUN = 30
Dynamic = Callable[[AsyncSession, mcp_gateway.Grant], Awaitable[dict[str, mcp_gateway.BuiltinTool]]]


def tools_for(spec: agents.ResolvedAgentSpec) -> list[str]:
    return [
        local_commands.tool_name(ref.removeprefix(local_commands.SKILL_PREFIX))
        for ref in spec.builtin_tools
        if ref.startswith(local_commands.SKILL_PREFIX)
    ]


def dynamic_tools(sessionmaker: async_sessionmaker[AsyncSession]) -> Dynamic:
    calls: Counter[str] = Counter()

    def handler_for(
        command_id: str,
    ) -> Callable[[mcp_gateway.Grant, dict[str, Any]], Awaitable[Any]]:
        async def call(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
            key = grant.run_id or grant.id
            if calls[key] >= MAX_PER_RUN:
                return f"Limit {MAX_PER_RUN} komend na jedno uruchomienie jest wykorzystany."
            async with sessionmaker() as s:
                try:
                    cmd = await local_commands.get(s, command_id)
                except DomainError:
                    return "Ta komenda została usunięta przez administratora."
                if not cmd.enabled:
                    return "Ta komenda jest wyłączona przez administratora."
            calls[key] += 1
            try:
                result = await local_commands.run(cmd, args)
            except DomainError as exc:
                return f"Nie uruchomiono: {exc.message}"
            async with sessionmaker() as s:
                audit.record(
                    s,
                    action="local_command.agent_run",
                    actor_type=audit.ActorType.AGENT,
                    actor_id=grant.agent_id,
                    run_id=grant.run_id,
                    target_type="local_command",
                    target_id=command_id,
                    data={
                        "on_behalf_of": grant.user_id,
                        "exit_code": result.exit_code,
                        "duration_ms": result.duration_ms,
                        "timed_out": result.timed_out,
                    },
                )
                await s.commit()
            return result.text()

        return call

    async def load(s: AsyncSession, grant: mcp_gateway.Grant) -> dict[str, mcp_gateway.BuiltinTool]:
        wanted = {n for n in grant.builtins if n.startswith(local_commands.TOOL_PREFIX)}
        if not wanted:
            return {}
        out: dict[str, mcp_gateway.BuiltinTool] = {}
        for cmd in await local_commands.list_commands(s, only_enabled=True):
            name, description, schema = local_commands.describe_tool(cmd)
            if name in wanted:
                out[name] = mcp_gateway.BuiltinTool(
                    name=name,
                    description=description,
                    input_schema=schema,
                    handler=handler_for(cmd.id),
                    read_only=False,
                )
        return out

    return load
