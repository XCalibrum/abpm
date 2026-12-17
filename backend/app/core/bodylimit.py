# SPDX-License-Identifier: LicenseRef-ABPM
"""Limit rozmiaru ciała żądania dla całego API.

FastAPI wczytuje ciało (JSON albo plik z formularza) zanim sprawdzi logowanie czy token webhooka, więc bez limitu
każdy z sieci mógłby wysłać kilka gigabajtów na ``/api/hooks/x`` i zająć pamięć albo dysk serwera. Instalacja bez
nginx (API serwuje też UI) nie ma innego limitu. Liczymy zarówno nagłówek ``Content-Length``, jak i bajty faktycznie
odebrane (żądanie bez nagłówka, ``Transfer-Encoding: chunked``).
"""

from __future__ import annotations

from collections.abc import Iterable

from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

DEFAULT_LIMIT = 50 * 1024 * 1024


class _TooLarge(HTTPException):
    """Wyjątek HTTP, bo FastAPI zamienia inne błędy odczytu ciała na 400 „błąd parsowania”."""

    def __init__(self, limit: int) -> None:
        super().__init__(413, f"Żądanie jest za duże. Najwyżej {limit // (1024 * 1024)} MB.")


def _refusal(limit: int) -> JSONResponse:
    mb = limit // (1024 * 1024)
    message = f"Żądanie jest za duże. Najwyżej {mb} MB."
    return JSONResponse(
        {"error": {"code": "request_too_large", "message": message, "issues": []}},
        status_code=413,
    )


class BodyLimitMiddleware:
    """``exempt`` to początki ścieżek z własnym, większym limitem liczonym w trakcie odbioru (paczka aktualizacji)."""

    def __init__(
        self, app: ASGIApp, limit: int = DEFAULT_LIMIT, exempt: Iterable[str] = ()
    ) -> None:
        self.app = app
        self.limit = limit
        self.exempt = tuple(exempt)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["path"].startswith(self.exempt):
            await self.app(scope, receive, send)
            return
        for name, value in scope.get("headers", []):
            if name == b"content-length":
                try:
                    declared = int(value)
                except ValueError:
                    declared = 0
                if declared > self.limit:
                    await _refusal(self.limit)(scope, receive, send)
                    return
        received = 0
        started = False

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.limit:
                    raise _TooLarge(self.limit)
            return message

        async def tracking_send(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, limited_receive, tracking_send)
        except _TooLarge:
            if not started:
                await _refusal(self.limit)(scope, receive, send)
