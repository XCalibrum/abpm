# SPDX-License-Identifier: LicenseRef-ABPM
"""Przerwa na przeniesienie bazy: zmiany czekają, odczyt działa.

``freeze`` włącza ją na tym węźle (``app.database_move`` pilnuje wszystkich). Żądania, które coś zmieniają, dostają
wtedy 503 z czytelnym komunikatem, zamiast czekać na blokadę bazy.
"""

from __future__ import annotations

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

MESSAGE = "Trwa przenoszenie bazy danych. Zapis będzie możliwy za chwilę."
SAFE = {"GET", "HEAD", "OPTIONS"}
_frozen = False


def freeze(on: bool) -> None:
    global _frozen
    _frozen = on


def frozen() -> bool:
    return _frozen


class MaintenanceMiddleware:
    def __init__(self, app: ASGIApp, exempt: tuple[str, ...] = ()) -> None:
        self.app = app
        self.exempt = exempt

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            _frozen
            and scope["type"] == "http"
            and scope["method"] not in SAFE
            and not scope["path"].startswith(self.exempt)
        ):
            body = {"error": {"code": "database.moving", "message": MESSAGE, "issues": []}}
            await JSONResponse(body, status_code=503, headers={"Retry-After": "5"})(
                scope, receive, send
            )
            return
        await self.app(scope, receive, send)
