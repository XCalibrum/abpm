# SPDX-License-Identifier: LicenseRef-ABPM
"""Odrzuca znak NUL (U+0000) w żądaniach — PostgreSQL nie przyjmie go w tekście ani w JSON.

Jedno miejsce dla wszystkich endpointów: sprawdza ciało (sekwencja ``\\u0000`` w JSON) i adres
zapytania (``%00``), więc tytuł, opis czy dowolne pole formularza daje 422 po ludzku zamiast 500.
To pierwsza linia obrony; siatką bezpieczeństwa jest mapowanie błędów bazy w ``app.core.errors``.
"""

from __future__ import annotations

import re

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.errors import nul_body

# sekwencja ``\u0000`` poprzedzona parzystą liczbą ukośników to prawdziwy escape, a nie dosłowny tekst
_JSON_NUL = re.compile(rb"(?<!\\)(?:\\\\)*\\u0000")
_METHODS = {"POST", "PUT", "PATCH"}


def _refusal() -> JSONResponse:
    return JSONResponse(nul_body(), status_code=422)


def media_type(headers: dict[bytes, bytes]) -> str:
    """Typ nośnika bez parametrów i wielkości liter (``Application/JSON; charset=utf-8`` → ``application/json``)."""
    return headers.get(b"content-type", b"").decode("latin-1").split(";")[0].strip().lower()


#: trasy, których ciałem są bajty, a nie tekst: paczka ZIP dodatku (nagrania przepuszcza typ ``audio/``)
_BINARY_PATHS = ("/api/addons/upload",)


class NulGuardMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        if b"%00" in scope.get("query_string", b""):
            await _refusal()(scope, receive, send)
            return
        media = media_type(dict(scope["headers"]))
        # pliki (multipart) mogą zawierać dowolne bajty; każde inne ciało (JSON, ``+json``, brak
        # nagłówka, tekst) sprawdzamy — parser aplikacji potrafi je odczytać jako JSON
        # nagranie to bajty, a FastAPI nie czyta ``audio/*`` jako JSON
        binary = scope["path"] in _BINARY_PATHS or media.startswith("audio/")
        if scope["method"] not in _METHODS or media.startswith("multipart/") or binary:
            await self.app(scope, receive, send)
            return
        chunks: list[bytes] = []
        while True:
            message = await receive()
            if message["type"] != "http.request":  # klient się rozłączył
                return
            chunks.append(message.get("body", b""))
            if not message.get("more_body", False):
                break
        body = b"".join(chunks)
        form_nul = media == "application/x-www-form-urlencoded" and b"%00" in body
        if b"\x00" in body or _JSON_NUL.search(body) or form_nul:
            await _refusal()(scope, receive, send)
            return
        replayed = False

        async def replay() -> Message:
            nonlocal replayed
            if not replayed:
                replayed = True
                return {"type": "http.request", "body": body, "more_body": False}
            return await receive()

        await self.app(scope, replay, send)
