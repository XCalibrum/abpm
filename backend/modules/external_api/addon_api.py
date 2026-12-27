# SPDX-License-Identifier: LicenseRef-ABPM
"""Dodatki w API aplikacji: ``/api/ext/v1/addons/<id>/...`` i ich flagi w ``features``.

Platforma sprawdza token, zakres, włączenie dodatku i uprawnienie osoby (``clients.ADDON_ACCESS``), dopiero potem
woła trasę z ``router.client_api`` dodatku. Aplikacja nie dosięga tras ``/api/x/<id>`` (układanie, ustawienia).
"""

from __future__ import annotations

from typing import Any

from fastapi import Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import DomainError
from modules import audit, processes
from modules.addons import CLIENT, ClientCall
from modules.external_api import agent_chat, api, push
from modules.external_api.clients import ADDON_ACCESS, Client
from modules.external_api.deps import Caller, scope
from modules.identity import Principal

#: nagłówki żądania, które widzi trasa dodatku (bez tokenu i ciasteczek)
FORWARDED = frozenset({b"content-type", b"content-length", b"accept", b"accept-language", b"host"})


def _missing() -> DomainError:
    return DomainError("not_found", "Nie ma takiego adresu.", status_code=404)


def _app(request: Request, addon_id: str) -> Any:
    return request.app.state.client_addons().client_app(addon_id)


def features(request: Request, client: Client, p: Principal) -> dict[str, bool]:
    """``True`` tylko, gdy dodatek jest zainstalowany, włączony, ma trasy dla aplikacji, a osoba ma uprawnienie."""
    return {
        a.feature: client.channel in a.channels
        and p.can(a.permission)
        and _app(request, addon_id) is not None
        for addon_id, a in ADDON_ACCESS.items()
    }


async def _process_allowed(s: AsyncSession, client: Client, row: Any) -> bool:
    spec = await processes.published_spec(s, row)
    return spec.channel(client.channel) is not None and not await api.integration_off(
        s, client.channel
    )


async def _agent_allowed(s: AsyncSession, client: Client, row: Any) -> bool:
    return await agent_chat.enabled(s, client) and agent_chat.shown(row, client)


async def forward(request: Request, s: AsyncSession, addon_id: str, path: str) -> Response:
    access = ADDON_ACCESS.get(addon_id)
    if access is None:
        raise _missing()
    caller: Caller = await scope(access.scope)(request, s)
    client, p = caller.client, caller.principal
    app = _app(request, addon_id) if client.channel in access.channels else None
    if app is None:
        raise _missing()
    p.require(access.permission)
    await s.close()  # trasa dodatku otwiera własną sesję

    call = ClientCall(
        p,
        client.id,
        client.name,
        request.client.host if request.client else None,
        lambda ss, row: _process_allowed(ss, client, row),
        lambda ss, row: _agent_allowed(ss, client, row),
    )
    inner = "/" + path
    keys = ("type", "asgi", "http_version", "method", "scheme", "query_string", "client", "server")
    sub_scope: dict[str, Any] = {k: request.scope[k] for k in keys if k in request.scope}
    sub_scope.update(
        path=inner,
        raw_path=inner.encode(),
        root_path="",
        headers=[h for h in request.scope["headers"] if h[0] in FORWARDED],
    )
    status, headers, body = 500, [], bytearray()

    async def send(message: Any) -> None:
        nonlocal status, headers
        if message["type"] == "http.response.start":
            status, headers = message["status"], message.get("headers", [])
        elif message["type"] == "http.response.body":
            body.extend(message.get("body", b""))

    app.state.container = request.app.state.container
    token = CLIENT.set(call)
    try:
        await app(sub_scope, request.receive, send)
    finally:
        CLIENT.reset(token)

    container = request.app.state.container
    async with container.db.sessionmaker() as ss:
        if request.method != "GET":
            audit.record(
                ss,
                action="ext.addon_call",
                actor_type="user",
                actor_id=p.user_id,
                outcome="success" if status < 400 else "failure",
                target_type="addon",
                target_id=addon_id,
                data={"client": client.id, "path": inner[:200], "status": status},
                ip=call.ip,
            )
            await ss.commit()
        for run_id in call.started:
            await push.watch(ss, client, caller.access.grant.id, run_id)

    response = Response(bytes(body), status_code=status)
    for name, value in headers:
        if name.lower() == b"content-type":
            response.headers["content-type"] = value.decode("latin-1")
    response.headers["cache-control"] = "no-store"
    return response
