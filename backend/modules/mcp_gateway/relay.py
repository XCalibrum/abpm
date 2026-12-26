# SPDX-License-Identifier: LicenseRef-ABPM
"""Przekaźnik podpisujący: agent CLI mówi MCP do XBPM, XBPM podpisuje każde żądanie i przekazuje dalej.

Tylko dla serwerów HTTP z poświadczeniem SigV4. Klucze nie opuszczają XBPM. Żądanie musi nieść dwie rzeczy:
przepustkę uruchomienia (``Authorization``) i zaszyfrowany zakres (serwer, dozwolone narzędzia, skrót przepustki),
który wystawia XBPM przy starcie przebiegu. Zakresu nie da się zmienić ani użyć z inną przepustką, więc przepustka
jednego agenta nie otwiera serwerów, których ten agent nie dostał. Wygaśnięcie i unieważnienie przebiegu kończą dostęp.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import AsyncIterator
from typing import Any

import httpx
from starlette.background import BackgroundTask
from starlette.requests import Request
from starlette.responses import JSONResponse, Response, StreamingResponse

from app.core import crypto, world
from app.core.errors import DomainError
from app.core.outbound import OutboundDenied
from modules import audit
from modules.mcp_gateway import external, grants, server
from modules.mcp_gateway.models import McpServer

PATH = "/api/mcp/relay"
SCOPE_HEADER = "x-abpm-relay"
_CONTEXT = "mcp-relay"
TIMEOUT = 300.0
#: nagłówki MCP przekazywane do serwera (``Authorization`` agenta to przepustka XBPM i nigdy nie wychodzi dalej)
FORWARD_REQUEST = (
    "accept",
    "content-type",
    "mcp-session-id",
    "mcp-protocol-version",
    "last-event-id",
)
FORWARD_RESPONSE = ("content-type", "mcp-session-id", "mcp-protocol-version")
#: gdy agent ma tylko wybrane narzędzia, przekaźnik przepuszcza wyłącznie to, czego one potrzebują
LIMITED_METHODS = ("initialize", "ping", "tools/list", "tools/call")


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def config(base_url: str, token: str, server_id: str, tools: list[str] | None) -> dict[str, Any]:
    """Wpis ``mcpServers`` dla agenta: adres przekaźnika zamiast adresu serwera, bez żadnych kluczy."""
    scope = crypto.seal({"s": server_id, "t": tools, "g": _token_hash(token)}, _CONTEXT)
    return {
        "type": "http",
        "url": base_url.rstrip("/") + PATH,
        "headers": {"Authorization": f"Bearer {token}", SCOPE_HEADER: scope[crypto.SEALED]},
    }


def _scope(request: Request, token: str) -> dict[str, Any] | None:
    try:
        data = crypto.unseal({crypto.SEALED: request.headers.get(SCOPE_HEADER, "")}, _CONTEXT)
    except (ValueError, TypeError):
        return None
    return data if isinstance(data, dict) and data.get("g") == _token_hash(token) else None


def _refuse(message: str, status: int, rpc_id: Any = None) -> JSONResponse:
    return JSONResponse(server.error(rpc_id, server.INVALID_REQUEST, message), status)


async def forward(container: Any, request: Request, token: str | None, raw: bytes) -> Response:
    world.forbid("mcp.relay", "Zewnętrzne serwery MCP są w bliźniaku niedostępne.")
    message: dict[str, Any] = {}
    if request.method == "POST":
        try:
            parsed = json.loads(raw)
        except (ValueError, RecursionError):
            return _refuse("Niepoprawny JSON.", 400)
        if not isinstance(parsed, dict):
            return _refuse("Wsadowe żądania nie są obsługiwane.", 400)
        message = parsed
    method = str(message.get("method") or "")
    rpc_id = message.get("id")
    gateway = container.services

    # sesja bazy zamknięta przed połączeniem z serwerem: strumień odpowiedzi nie może trzymać blokady
    async with container.db.sessionmaker() as s:
        grant = await grants.verify(s, token) if token else None
        scope = _scope(request, token) if grant and token else None
        if grant is None or scope is None:
            return _refuse("Brak ważnej przepustki MCP.", 401)
        row = await s.get(McpServer, str(scope.get("s")))
        if row is None or not await external.needs_relay(s, row):
            return _refuse("Ten serwer MCP nie jest już dostępny przez przekaźnik.", 404, rpc_id)
        url, name, cred_id, server_id = row.url or "", row.name, row.credential_id, row.id

    allowed = scope.get("t")
    tool = None
    if method == "tools/call":
        params = message.get("params")
        tool = str(params.get("name")) if isinstance(params, dict) else ""
    if allowed is not None and method:
        permitted = method in LIMITED_METHODS or method.startswith("notifications/")
        if not permitted or (tool is not None and tool not in allowed):
            return JSONResponse(
                server.error(rpc_id, server.METHOD_NOT_FOUND, "Agent nie ma tego narzędzia.")
            )

    try:
        _, auth = await gateway.http_auth(cred_id)
    except DomainError as exc:
        return _refuse(exc.message, 502, rpc_id)
    if tool is not None:
        async with container.db.sessionmaker() as s:
            audit.record(
                s,
                action="mcp_server.relay_call",
                actor_type=audit.ActorType.AGENT,
                actor_id=grant.agent_id,
                target_type="mcp_server",
                target_id=server_id,
                run_id=grant.run_id,
                data={"name": name, "tool": tool[:64]},
            )
            await s.commit()

    client = gateway.http.client(timeout=TIMEOUT, allow_local=external.is_local_url(url))
    try:
        upstream = await client.send(
            client.build_request(
                request.method,
                url,
                headers={k: request.headers[k] for k in FORWARD_REQUEST if k in request.headers},
                # treść po ponownym zapisie: serwer dostaje dokładnie to, co przekaźnik sprawdził
                content=json.dumps(message, ensure_ascii=False).encode() if message else b"",
            ),
            auth=auth,
            stream=True,
        )
    except (OutboundDenied, httpx.HTTPError) as exc:
        await client.aclose()
        reason = exc.message if isinstance(exc, OutboundDenied) else type(exc).__name__
        return _refuse(f"Nie udało się połączyć z serwerem MCP ({reason}).", 502, rpc_id)

    async def close() -> None:
        await upstream.aclose()
        await client.aclose()

    if upstream.status_code in (401, 403):
        # nie oddajemy 401 agentowi: CLI uznałby, że ma się logować do XBPM
        await close()
        return _refuse(
            f"Serwer MCP odrzucił podpisane żądanie (kod {upstream.status_code}). "
            "Sprawdź poświadczenie serwera.",
            502,
            rpc_id,
        )

    async def stream() -> AsyncIterator[bytes]:
        try:
            async for chunk in upstream.aiter_bytes():
                yield chunk
        finally:
            await close()

    return StreamingResponse(
        stream(),
        status_code=upstream.status_code,
        headers={k: upstream.headers[k] for k in FORWARD_RESPONSE if k in upstream.headers},
        background=BackgroundTask(close),
    )
