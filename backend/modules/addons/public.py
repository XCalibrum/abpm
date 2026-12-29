# SPDX-License-Identifier: LicenseRef-ABPM
"""Publiczna strona dodatku: trasy bez logowania pod ``/api/public-x/<id>/<token>``.

Dodatek ma ją tylko wtedy, gdy w ``addon.json`` jest ``"public": true``. Trasy to osobny ``router.public_api``
(ścieżki od ``/{token}``), więc zwykłe trasy dodatku zostają zamknięte. Token nadaje i sprawdza dodatek.
Interfejs to jeden samodzielny moduł ``web/public.js``. Przez most (``via_bridge``) strona działa tylko, gdy
``router.public_external(token)`` się na to zgodzi. Każda odmowa to ten sam 404.
"""

from __future__ import annotations

import re

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.core.errors import DomainError, install_error_handlers
from app.core.ratelimit import RateLimiter
from modules.addons.deps import addons_of
from modules.addons.service import ID, Loaded

#: token krótszy niż 16 znaków dałoby się zgadnąć
TOKEN = re.compile(r"[A-Za-z0-9_-]{16,200}")
SCRIPT = "public.js"
#: żądania na minutę z jednego adresu IP
RATE_LIMIT = 240


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(
        {"error": {"code": code, "message": message, "issues": []}}, status_code=status
    )


def dispatch_public(main: FastAPI, *, via_bridge: bool = False) -> ASGIApp:
    limiter = RateLimiter(RATE_LIMIT)
    apps: dict[str, tuple[object, FastAPI]] = {}

    def find(addon_id: str) -> Loaded | None:
        if not ID.match(addon_id):
            return None
        try:
            loaded = addons_of(main.state).load(addon_id)
        except DomainError:
            apps.pop(addon_id, None)
            return None
        return loaded if loaded.manifest.get("public") is True else None

    async def app(scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return
        client = scope.get("client")
        if not limiter.allow(client[0] if client else ""):
            limited = _error(429, "addons.rate_limited", "Zbyt wiele żądań. Zwolnij.")
            await limited(scope, receive, send)
            return
        missing = _error(404, "not_found", "Nie ma takiej strony.")
        path = str(scope["path"]).removeprefix(str(scope.get("root_path", "")))
        addon_id, _, rest = path.lstrip("/").partition("/")
        loaded = find(addon_id)
        if loaded is None:
            await missing(scope, receive, send)
            return
        if rest == SCRIPT and scope["method"] in ("GET", "HEAD"):
            file = addons_of(main.state).folder(addon_id) / "web" / SCRIPT
            found = FileResponse(file, media_type="text/javascript") if file.is_file() else missing
            await found(scope, receive, send)
            return
        routes = getattr(loaded.router, "public_api", None)
        token = rest.split("/", 1)[0]
        if routes is None or not TOKEN.fullmatch(token):
            await missing(scope, receive, send)
            return
        if via_bridge:
            allows = getattr(loaded.router, "public_external", None)
            if allows is None or await allows(token) is not True:
                await missing(scope, receive, send)
                return
        cached = apps.get(addon_id)
        if cached is None or cached[0] is not routes:
            sub = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
            install_error_handlers(sub)
            sub.include_router(routes, prefix=f"/{addon_id}")
            cached = apps[addon_id] = (routes, sub)
        cached[1].state.container = main.state.container
        scope.setdefault("state", {})["via_bridge"] = via_bridge
        await cached[1](scope, receive, send)

    return app
