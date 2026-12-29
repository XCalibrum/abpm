# SPDX-License-Identifier: LicenseRef-ABPM
"""CORS tylko dla publicznych tras stron (także przez most): paczka wgrana na serwer właściciela czyta stąd dane.

Zgodę dostaje wyłącznie źródło z listy włączonej publikacji (tej samej, która pozwala na ramkę). Bez ciasteczek
(``Access-Control-Allow-Credentials`` nie jest wysyłane), więc stron „tylko dla zalogowanych” to nie dotyczy.
Wyłączona publikacja i nieznany token nie dają zgody.
"""

from __future__ import annotations

import re

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.errors import NotFound
from modules import settings
from modules.pages import publication

#: ``/frame`` to pytanie serwera plików, nie przeglądarki
_PATH = re.compile(r"/api/(?P<bridge>bridge/)?public-pages/(?P<token>[A-Za-z0-9_-]{1,100})(/.*)?")
#: początki tras, których ogólne ustawienie CORS aplikacji nie dotyczy
PREFIXES = ("/api/public-pages/", "/api/bridge/public-pages/")
METHODS = "GET, POST, PUT"
HEADERS = "Content-Type, Accept, Accept-Language, X-XBPM-Guest"


class PageCorsMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def _allowed(self, scope: Scope, token: str, bridge: bool, origin: str) -> bool:
        container = getattr(scope["app"].state, "container", None)
        if container is None:
            return False
        async with container.db.sessionmaker() as s:
            try:
                pub = await publication.by_token(s, token)
            except NotFound:
                return False
            if pub.login_required or origin.lower() not in pub.origins:
                return False
            if not bridge:
                return True
            return pub.external and bool(await settings.get_value(s, settings.BRIDGE_ENABLED))

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        found = _PATH.fullmatch(str(scope.get("path", ""))) if scope["type"] == "http" else None
        origin = Headers(scope=scope).get("origin", "") if found else ""
        if found is None or not origin:
            await self.app(scope, receive, send)
            return
        allowed = await self._allowed(scope, found["token"], bool(found["bridge"]), origin)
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
                out = MutableHeaders(scope=message)
                out.append("Vary", "Origin")
                if allowed:
                    out["Access-Control-Allow-Origin"] = origin
            await send(message)

        await self.app(scope, receive, send_with_cors)
