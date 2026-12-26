# SPDX-License-Identifier: LicenseRef-ABPM
"""Brama MCP a pochodzenie danych: przed wywołaniem zgłasza argumenty, po nim pochodzenie wyniku.

Sama obserwacja. Błąd obserwatora zostaje w logu, a narzędzie działa tak samo z nim i bez niego.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from modules import services
from modules.mcp_gateway.catalog import ToolInfo

if TYPE_CHECKING:
    from modules.mcp_gateway.server import BuiltinTool, Context

log = logging.getLogger(__name__)
#: narzędzia komend lokalnych (A33): każdy argument trafia do wiersza poleceń
COMMAND_PREFIX = "cmd_"


async def before(ctx: Context, tool: ToolInfo | BuiltinTool, args: dict[str, Any]) -> None:
    watch, run_id = ctx.services.watch, ctx.grant.run_id
    if watch is None or run_id is None:
        return
    try:
        if isinstance(tool, ToolInfo):
            svc = await services.get(ctx.session, tool.ref.service_id)
            op = services.operations_of(svc)[tool.ref.operation]
            shape = services.operation_shape(svc, tool.ref.operation, op)
        else:
            shape = services.ToolShape(
                name=tool.name,
                title=tool.name,
                schema=tool.input_schema,
                read_only=tool.read_only,
                runs_command=tool.name.startswith(COMMAND_PREFIX),
            )
        await watch.agent_call(run_id, shape, args, "gateway")
    except Exception:
        log.warning("Pochodzenie argumentów %s pominięte", tool.name, exc_info=True)


async def after(ctx: Context, tool: ToolInfo | BuiltinTool, value: Any) -> None:
    """``value``: wynik narzędzia wbudowanego. Dla usługi liczy się tylko jej ustawienie „Dane z zewnątrz”."""
    watch, run_id = ctx.services.watch, ctx.grant.run_id
    if watch is None or run_id is None:
        return
    try:
        if isinstance(tool, ToolInfo):
            svc = await services.get(ctx.session, tool.ref.service_id)
            await watch.agent_read(run_id, services.response_mark(svc))
        else:
            await watch.builtin_read(run_id, tool.name, value)
    except Exception:
        log.warning("Pochodzenie wyniku %s pominięte", tool.name, exc_info=True)
