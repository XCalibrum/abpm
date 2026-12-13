# SPDX-License-Identifier: LicenseRef-ABPM
"""Ochrona przed CSRF dla sesji w ciasteczku (Fetch Metadata, OWASP CSRF Cheat Sheet).

Ciasteczko sesji ma ``SameSite=Lax``, więc obca strona nie wyśle go zwykłym żądaniem POST. Lax nie chroni jednak
przed stronami z tej samej domeny nadrzędnej (np. inna aplikacja pod ``*.firma.pl``). Dlatego żądanie zmieniające
dane, które niesie ciasteczko sesji, a nie ma nagłówka ``Authorization``, musi przyjść z tego samego źródła:
przeglądarka mówi to w ``Sec-Fetch-Site`` (``same-origin`` albo ``none``), a starsza w ``Origin``.
Webhooki, klienci OAuth i agenci z przepustką nie wysyłają ciasteczka, więc ich to nie dotyczy.
"""

from __future__ import annotations

from collections.abc import Iterable
from urllib.parse import urlsplit

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
MESSAGE = "Żądanie przyszło z innej strony i zostało odrzucone. Odśwież XBPM i spróbuj ponownie."


def _origin(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}".lower() if parts.scheme and parts.netloc else ""


class CsrfGuardMiddleware:
    def __init__(self, app: ASGIApp, cookie: str, trusted_origins: Iterable[str] = ()) -> None:
        self.app = app
        self.cookie = cookie
        self.trusted = {_origin(o) for o in trusted_origins} - {""}

    def _allowed(self, scope: Scope, headers: Headers) -> bool:
        if scope["method"] in SAFE_METHODS or "authorization" in headers:
            return True
        if f"{self.cookie}=" not in headers.get("cookie", ""):
            return True
        site = headers.get("sec-fetch-site")
        if site is not None:
            return site in ("same-origin", "none")
        origin = headers.get("origin")
        if origin is None:
            return True  # klient spoza przeglądarki albo bardzo stara przeglądarka bez nagłówków
        own = {f"{proto}://{headers.get('host', '')}".lower() for proto in ("http", "https")}
        return _origin(origin) in own | self.trusted

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or self._allowed(scope, Headers(scope=scope)):
            await self.app(scope, receive, send)
            return
        body = {"error": {"code": "csrf.rejected", "message": MESSAGE, "issues": []}}
        await JSONResponse(body, status_code=403)(scope, receive, send)
