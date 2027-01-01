# SPDX-License-Identifier: LicenseRef-ABPM
"""Język użytkownika w bieżącym żądaniu (nagłówek ``Accept-Language``), np. do komunikatów z tłumaczeń.

Praca w tle (procesy, harmonogramy) nie ma żądania, więc zostaje język podstawowy.
"""

from __future__ import annotations

import re
from contextvars import ContextVar

from starlette.types import ASGIApp, Receive, Scope, Send

_LOCALE: ContextVar[str] = ContextVar("locale", default="")
_TAG = re.compile(r"[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})?")


def current() -> str:
    """Kod języka żądania albo pusty tekst."""
    return _LOCALE.get()


def parse(header: str) -> str:
    """Pierwszy język z ``Accept-Language``."""
    first = header.split(",")[0].split(";")[0].strip()
    return first if _TAG.fullmatch(first) else ""


class LocaleMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        header = next((v for k, v in scope["headers"] if k == b"accept-language"), b"")
        token = _LOCALE.set(parse(header.decode("latin-1")))
        try:
            await self.app(scope, receive, send)
        finally:
            _LOCALE.reset(token)
