# SPDX-License-Identifier: LicenseRef-ABPM
"""Usługa zewnętrzna w roli serwera MCP: tam, gdzie wybiera się serwer (źródło wiedzy, dodatki), można wskazać
usługę. Jej narzędziami są włączone operacje (nazwa = operacja), a wywołanie idzie zwykłą bramą usług.

Osobnego wpisu w bazie nie ma: identyfikator usługi stoi tam, gdzie identyfikator serwera.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import DomainError, NotFound
from app.core.redaction import redact
from modules import services
from modules.identity import Principal
from modules.mcp_gateway import external
from modules.mcp_gateway.models import McpServer

SERVICE = "service"


@dataclass(frozen=True)
class ServiceServer:
    id: str
    name: str
    tools: list[dict[str, Any]]
    #: sam wiersz usługi, do sprawdzania widoczności i praw
    service: services.Service
    transport: str = SERVICE


Server = McpServer | ServiceServer


def of_service(svc: services.Service) -> ServiceServer:
    tools = [
        {
            "name": name,
            "description": op.description or op.title or name,
            "input_schema": op.input_schema(),
            "read_only": op.read_only,
        }
        for name, op in services.operations_of(svc).items()
        if op.enabled
    ]
    return ServiceServer(svc.id, svc.name, tools, svc)


async def get_any(s: AsyncSession, server_id: str) -> Server:
    """Zewnętrzny serwer MCP albo usługa o tym identyfikatorze."""
    if server := await s.get(McpServer, server_id):
        return server
    if svc := await s.get(services.Service, server_id):
        return of_service(svc)
    raise NotFound("serwer MCP", server_id)


def may_call(actor: Principal, server: Server, tool: str) -> bool:
    """Operacje zapisujące cudzej usługi wywołuje i podpina tylko jej właściciel."""
    return not isinstance(server, ServiceServer) or services.may_write(actor, server.service, tool)


async def call(
    server: ServiceServer,
    name: str,
    arguments: dict[str, Any],
    *,
    gateway: services.ServiceGateway,
    actor_type: str,
    actor_id: str | None,
) -> str:
    """Wynik jak z narzędzia MCP: sam tekst odpowiedzi, a błąd jako ``McpClientError``."""
    try:
        result = await gateway.call(
            server.id, name, arguments, actor_type=actor_type, actor_id=actor_id
        )
    except DomainError as exc:
        raise external.McpClientError(exc.message, "mcp.tool_error") from exc
    body = result.get("body")
    text = body if isinstance(body, str) else json.dumps(body, ensure_ascii=False, default=str)
    if not result.get("ok"):
        raise external.McpClientError(
            f"Usługa odpowiedziała błędem {result.get('status')}: {str(redact(text))[:300]}",
            "mcp.tool_error",
        )
    if len(text) > external.MAX_RESULT_CHARS:
        raise external.McpClientError("Odpowiedź narzędzia jest zbyt duża.", "mcp.too_big")
    return text
