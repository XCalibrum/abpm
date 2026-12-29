# SPDX-License-Identifier: LicenseRef-ABPM
"""Ochrona przed CSRF dla sesji w ciasteczku (Fetch Metadata, OWASP CSRF Cheat Sheet).

Ciasteczko sesji ma ``SameSite=Lax``, więc obca strona nie wyśle go zwykłym żądaniem POST. Lax nie chroni jednak
przed stronami z tej samej domeny nadrzędnej (np. inna aplikacja pod ``*.firma.pl``). Dlatego żądanie zmieniające
dane, które niesie ciasteczko sesji, a nie ma nagłówka ``Authorization``, musi przyjść z tego samego źródła:
przeglądarka mówi to w ``Sec-Fetch-Site`` (``same-origin`` albo ``none``), a starsza w ``Origin``.
Webhooki, klienci OAuth i agenci z przepustką nie wysyłają ciasteczka, więc ich to nie dotyczy.

Bez logowania (``open_mode(scope)`` prawdziwe, tylko poza ``prod``) każde żądanie ma prawa administratora, choć nie niesie ciasteczka.
Wtedy ta sama kontrola obejmuje wszystkie żądania poza publicznymi trasami z tokenem (``public_prefixes``), a
``allowed_hosts`` odrzuca obcy nagłówek ``Host`` (DNS rebinding: obca domena wskazująca na 127.0.0.1).
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from urllib.parse import urlsplit

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
MESSAGE = "Żądanie przyszło z innej strony i zostało odrzucone. Odśwież XBPM i spróbuj ponownie."
HOST_MESSAGE = "Bez logowania XBPM odpowiada tylko pod adresem lokalnym. Włącz logowanie, by użyć innego adresu."
LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "[::1]", "::1"})


def _origin(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}".lower() if parts.scheme and parts.netloc else ""


def host_name(host: str) -> str:
    """Nazwa z nagłówka ``Host`` bez portu (``[::1]:8100`` → ``[::1]``)."""
    host = host.strip().lower()
    if host.startswith("["):
        return host.split("]", 1)[0] + "]"
    return host.rsplit(":", 1)[0] if host.count(":") == 1 else host


class CsrfGuardMiddleware:
    def __init__(
        self,
        app: ASGIApp,
        cookie: str,
        trusted_origins: Iterable[str] = (),
        *,
        also: Iterable[str] = (),
        open_mode: Callable[[Scope], bool] | None = None,
        public_prefixes: Iterable[str] = (),
        allowed_hosts: Iterable[str] | None = None,
    ) -> None:
        self.app = app
        #: ciasteczko sesji i inne, którymi się logujemy (urządzenia w kiosku)
        self.cookies = (cookie, *also)
        self.trusted = {_origin(o) for o in trusted_origins} - {""}
        self.open_mode = open_mode
        self.public = tuple(public_prefixes)
        self.hosts = (
            None if allowed_hosts is None else {host_name(h) for h in allowed_hosts} | LOCAL_HOSTS
        )

    def _allowed(self, scope: Scope, headers: Headers) -> bool:
        if scope["method"] in SAFE_METHODS or "authorization" in headers:
            return True
        if self.open_mode is not None and self.open_mode(scope):
            if scope["path"].startswith(self.public):
                return True
        elif not any(f"{name}=" in headers.get("cookie", "") for name in self.cookies):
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
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = Headers(scope=scope)
        if self.hosts is not None and host_name(headers.get("host", "")) not in self.hosts:
            body = {"error": {"code": "host.rejected", "message": HOST_MESSAGE, "issues": []}}
            await JSONResponse(body, status_code=421)(scope, receive, send)
            return
        if self._allowed(scope, headers):
            await self.app(scope, receive, send)
            return
        body = {"error": {"code": "csrf.rejected", "message": MESSAGE, "issues": []}}
        await JSONResponse(body, status_code=403)(scope, receive, send)
