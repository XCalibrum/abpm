# SPDX-License-Identifier: LicenseRef-ABPM
"""CORS dla tras wołanych przez aplikacje (panel Outlooka w przeglądarce): tylko źródła z listy w Ustawieniach.

Zgoda bez ciasteczek (``Access-Control-Allow-Credentials`` nie jest wysyłane), bo API zewnętrzne przyjmuje wyłącznie
token w nagłówku ``Authorization``. Źródło spoza listy dostaje odpowiedź bez zgody, więc przeglądarka jej nie odda.
Lista jest czytana z bazy najwyżej co ``TTL`` sekund.
"""

from __future__ import annotations

import time
from urllib.parse import urlsplit

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from modules import settings

#: trasy aplikacji z własną zgodą CORS (także przez most)
PREFIXES = (
    "/api/ext/v1/",
    "/.well-known/oauth-authorization-server",
    "/api/bridge/.well-known/oauth-authorization-server",
    "/api/ext/oauth/token",
    "/api/ext/oauth/revoke",
    "/api/bridge/ext/v1/",
    "/api/bridge/ext/oauth/token",
    "/api/bridge/ext/oauth/revoke",
)
TTL = 15.0
METHODS = "GET, POST, OPTIONS"
HEADERS = "Authorization, Content-Type, Accept, Accept-Language"


def origin_of(url: str) -> str:
    parts = urlsplit(url.strip())
    return f"{parts.scheme}://{parts.netloc}".lower() if parts.scheme and parts.netloc else ""


class ExtCorsMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app
        self._allowed: frozenset[str] = frozenset()
        self._read_at = -TTL

    async def _origins(self, scope: Scope) -> frozenset[str]:
        if time.monotonic() - self._read_at < TTL:
            return self._allowed
        container = getattr(scope["app"].state, "container", None)
        if container is None:
            return frozenset()
        async with container.db.sessionmaker() as s:
            raw = await settings.get_value(s, settings.EXT_CORS)
        self._allowed = frozenset(origin_of(x) for x in settings.url_lines(raw)) - {""}
        self._read_at = time.monotonic()
        return self._allowed

    @staticmethod
    def prefixes() -> tuple[str, ...]:
        return PREFIXES

    def forget(self) -> None:
        """Po zmianie ustawienia (testy, zapis w UI na tym węźle) lista czytana jest od razu."""
        self._read_at = -TTL

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not str(scope.get("path", "")).startswith(PREFIXES):
            await self.app(scope, receive, send)
            return
        origin = Headers(scope=scope).get("origin", "")
        allowed = bool(origin) and origin.lower() in await self._origins(scope)
        if scope["method"] == "OPTIONS":
            headers = {"Vary": "Origin"}
            if allowed:
                headers.update(
                    {
                        "Access-Control-Allow-Origin": origin,
                        "Access-Control-Allow-Methods": METHODS,
                        "Access-Control-Allow-Headers": HEADERS,
                        "Access-Control-Max-Age": "600",
                    }
                )
            await Response(status_code=204, headers=headers)(scope, receive, send)
            return

        async def send_with_cors(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers.append("Vary", "Origin")
                if allowed:
                    headers["Access-Control-Allow-Origin"] = origin
            await send(message)

        await self.app(scope, receive, send_with_cors)
