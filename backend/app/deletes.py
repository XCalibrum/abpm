# SPDX-License-Identifier: LicenseRef-ABPM
"""Wykonanie usunięć zatwierdzonych przez człowieka (A46): ten sam kod narzędzia, ale z prawami decydującego.

Agent nie dostaje zgody do ręki. Po decyzji serwer woła narzędzie albo operację usługi sam, w imieniu osoby, która
kliknęła „Usuń”, więc jej uprawnienia i dostęp są sprawdzane w chwili usuwania.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.command_tools import Dynamic
from app.core.errors import DomainError
from modules import audit, human, identity, immunity, mcp_gateway, services
from modules.identity import Principal, access

#: powód w treści błędu, gdy rzecz zmieniła się od czasu prośby
CHANGED = immunity.deletes.CHANGED


def register(
    sessionmaker: async_sessionmaker[AsyncSession],
    gateway: services.ServiceGateway,
    builtins: dict[str, mcp_gateway.BuiltinTool],
    dynamic: list[Dynamic],
) -> None:
    """``dynamic`` to lista żywa: narzędzia dodatków dochodzą do niej przy starcie API."""

    def grant_for(request: Mapping[str, Any], principal: Principal) -> mcp_gateway.Grant:
        return mcp_gateway.Grant(
            id=mcp_gateway.DECIDED_GRANT,
            run_id=request.get("run_id"),
            agent_id=request.get("agent_id"),
            user_id=principal.user_id,
            tools=frozenset(),
            builtins=frozenset(request.get("builtins") or []),
        )

    async def tool_of(grant: mcp_gateway.Grant, name: str) -> mcp_gateway.BuiltinTool:
        if (tool := builtins.get(name)) is None:
            async with sessionmaker() as s:
                for load in dynamic:
                    if (tool := (await load(s, grant)).get(name)) is not None:
                        break
        if tool is None or not tool.destructive:
            raise DomainError("immunity.no_tool", "Tego narzędzia już nie ma.")
        return tool

    async def check_tool(request: Mapping[str, Any], principal: Principal) -> str:
        try:
            grant = grant_for(request, principal)
            tool = await tool_of(grant, str(request["name"]))
            if tool.describe is not None:
                await tool.describe(grant, dict(request.get("args") or {}))
        except DomainError as exc:
            return exc.message
        return ""

    async def run_tool(request: Mapping[str, Any], principal: Principal) -> str:
        grant = grant_for(request, principal)
        tool = await tool_of(grant, str(request["name"]))
        args = dict(request.get("args") or {})
        if tool.describe is not None:
            _, version = await tool.describe(grant, args)
            if version != request.get("version"):
                raise DomainError("immunity.changed", CHANGED)
        await tool.handler(grant, args)
        return "Usunięte."

    async def check_service(request: Mapping[str, Any], principal: Principal) -> str:
        async with sessionmaker() as s:
            try:
                svc = await services.get(s, str(request.get("service_id")))
            except DomainError as exc:
                return exc.message
        if not access.can_view(principal, svc.owner_id, svc.visibility, svc.id):
            return "Nie masz dostępu do tej usługi."
        return ""

    async def run_service(request: Mapping[str, Any], principal: Principal) -> str:
        if why := await check_service(request, principal):
            raise DomainError("immunity.forbidden", why)
        result = await gateway.call(
            str(request["service_id"]),
            str(request["name"]),
            dict(request.get("args") or {}),
            actor_type=audit.ActorType.USER,
            actor_id=principal.user_id,
            run_id=request.get("run_id"),
        )
        if result.get("held"):
            return "Zgoda zapisana. Wywołanie czeka jeszcze w poczekalni skutków."
        if not result["ok"]:
            raise DomainError(
                "immunity.service", f"Usługa odpowiedziała statusem {result['status']}."
            )
        return f"Wysłane do usługi, status {result['status']}."

    immunity.deletes.EXECUTORS.update(
        builtin=immunity.deletes.Executor(run_tool, check_tool),
        service=immunity.deletes.Executor(run_service, check_service),
        # krok „Wywołaj usługę” wywołuje silnik: tu tylko sprawdzenie praw decydującego przed zamknięciem zadania
        step=immunity.deletes.Executor(run_service, check_service),
    )

    async def check_task(
        s: AsyncSession, task: human.HumanTask, actor: identity.Principal, _: dict[str, Any]
    ) -> None:
        pending = [h for h in await immunity.deletes.of_task(s, task.id) if h.status == "pending"]
        if why := await immunity.deletes.check(pending, actor):
            raise DomainError("immunity.delete_forbidden", why, status_code=403)

    human.VALIDATORS["deletion"] = check_task
