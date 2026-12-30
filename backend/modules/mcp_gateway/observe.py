# SPDX-License-Identifier: LicenseRef-ABPM
"""Brama MCP a pochodzenie danych: przed wywołaniem bariera, po nim pochodzenie wyniku (A46).

Poza trybem blokady nic tu nie zatrzymuje wywołania, a błąd obserwatora zostaje w logu. W trybie blokady bariera
wstrzymuje wywołanie z obcą wartością w argumencie sterującym, a błąd sprawdzenia też je wstrzymuje.
"""

from __future__ import annotations

import functools
import logging
from typing import TYPE_CHECKING, Any

from modules import services
from modules.mcp_gateway.catalog import ToolInfo

if TYPE_CHECKING:
    from modules.mcp_gateway.server import BuiltinTool, Context

log = logging.getLogger(__name__)
#: narzędzia komend lokalnych (A33): każdy argument trafia do wiersza poleceń
COMMAND_PREFIX = "cmd_"
#: narzędzia zmieniające definicje i dane XBPM (A21): przy obcych danych steruje każdy argument, bo proces zapisany
#: przez agenta staje się potem zaufanym źródłem
BUILDER_PREFIX = "builder_"
UNCHECKED = "Bariera nie mogła sprawdzić wywołania, więc zostało wstrzymane."


async def _blocking(watch: services.ToolWatch) -> bool:
    try:
        return await watch.blocking()
    except Exception:
        return False


async def before(ctx: Context, tool: ToolInfo | BuiltinTool, args: dict[str, Any]) -> str:
    """Niepusty tekst: wywołania nie wolno wykonać, a to jest odpowiedź dla agenta."""
    watch, run_id = ctx.services.watch, ctx.grant.run_id
    if watch is None or run_id is None:
        return ""
    # usuwanie i komendy przy obcej treści są wstrzymywane także bez bariery, więc ich błąd sprawdzenia zatrzymuje
    strict = not isinstance(tool, ToolInfo) and (
        tool.destructive or tool.name.startswith(COMMAND_PREFIX)
    )
    try:
        request: dict[str, Any] | None = None
        describe = None
        if isinstance(tool, ToolInfo):
            svc = await services.get(ctx.session, tool.ref.service_id)
            op = services.operations_of(svc)[tool.ref.operation]
            shape = services.operation_shape(svc, tool.ref.operation, op)
            strict = shape.destructive
            if shape.destructive:
                request = {
                    "via": "service",
                    "name": tool.ref.operation,
                    "service_id": svc.id,
                    "args": args,
                }
        else:
            shape = services.ToolShape(
                name=tool.name,
                title=tool.name,
                schema=tool.input_schema,
                read_only=tool.read_only,
                runs_command=tool.name.startswith(COMMAND_PREFIX),
                all_control=tool.name.startswith(BUILDER_PREFIX) and not tool.read_only,
                destructive=tool.destructive,
            )
            if tool.destructive:
                request = {
                    "via": "builtin",
                    "name": tool.name,
                    "args": args,
                    "builtins": sorted(ctx.grant.builtins),
                    "agent_id": ctx.grant.agent_id,
                }
                if (found := tool.describe) is not None:
                    describe = functools.partial(found, ctx.grant, args)
        gate = await watch.gate_agent(run_id, shape, args, request=request, describe=describe)
    except Exception:
        log.warning("Bariera: pominięte %s", tool.name, exc_info=True)
        return UNCHECKED if strict or await _blocking(watch) else ""
    return "" if gate.ok else gate.message


async def after(
    ctx: Context, tool: ToolInfo | BuiltinTool, value: Any, args: dict[str, Any] | None = None
) -> str:
    """``value``: wynik narzędzia wbudowanego. Dla usługi liczy się tylko jej ustawienie „Dane z zewnątrz”.
    Niepusty tekst: wyniku nie wolno przekazać agentowi, a to jest odpowiedź zamiast niego."""
    watch, run_id = ctx.services.watch, ctx.grant.run_id
    if watch is None or run_id is None:
        return ""
    try:
        if isinstance(tool, ToolInfo):
            svc = await services.get(ctx.session, tool.ref.service_id)
            return await watch.agent_read(run_id, services.response_mark(svc))
        return await watch.builtin_read(run_id, tool.name, value, args)
    except Exception:
        log.warning("Pochodzenie wyniku %s pominięte", tool.name, exc_info=True)
        return ""
