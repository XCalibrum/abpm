# SPDX-License-Identifier: LicenseRef-ABPM
"""Healthcheck. Każdy dostaje tylko stan, wersję i liczbę przebiegów widzi zalogowany użytkownik i nadzorca węzłów
(nagłówek ``X-Node-Token``)."""

from __future__ import annotations

import hmac
from typing import Any

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import func, select, text

from app.about import about
from app.core.errors import DomainError
from app.deps import get_container
from app.version import VERSION
from modules.identity import sessions
from modules.identity.deps import current_user, session_token
from modules.runtime import ACTIVE, AgentRun

router = APIRouter(tags=["health"])


@router.get("/about", dependencies=[Depends(current_user)])
async def about_app() -> dict[str, Any]:
    """Wersja i licencja, bez danych instalacji (tylko po zalogowaniu: wersja ułatwia dobór podatności)."""
    return about()


async def _detailed(request: Request) -> bool:
    container = get_container(request)
    settings = container.settings
    node = settings.node_token.get_secret_value() if settings.node_token else ""
    if node and hmac.compare_digest(request.headers.get("x-node-token", ""), node):
        return True
    # ten sam komputer (nadzorca, instalator), z sieci przez proxy widać adres klienta
    if request.client is not None and request.client.host in ("127.0.0.1", "::1"):
        return True
    if not settings.auth_enabled:
        return True
    try:
        async with container.db.sessionmaker() as s:
            await sessions.authenticate(s, settings, session_token(request))
    except DomainError:
        return False
    return True


@router.get("/health")
async def health(request: Request, response: Response) -> dict[str, Any]:
    container = get_container(request)
    checks: dict[str, str] = {}
    try:
        async with container.db.engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception:
        checks["database"] = "error"
    ok = all(v == "ok" for v in checks.values())
    if not ok:
        response.status_code = 503
    if not await _detailed(request):
        return {"status": "ok" if ok else "degraded"}
    active = 0
    if ok:
        try:
            async with container.db.sessionmaker() as s:
                active = int(
                    await s.scalar(
                        select(func.count())
                        .select_from(AgentRun)
                        .where(AgentRun.status.in_(ACTIVE))
                    )
                    or 0
                )
        except Exception:
            active = 0
    # active_runs: uruchomienia agentów w toku — nadzorca `npm run dev` nie wyłącza starego węzła, dopóki pracuje;
    # engine_active: przebiegi procesów prowadzone przez ten węzeł; role: primary (praca w tle) | standby
    return {
        "status": "ok" if ok else "degraded",
        "checks": checks,
        "version": VERSION,
        "active_runs": active,
        "engine_active": container.engine.active_count(),
        "role": "primary" if getattr(request.app.state, "ticker", None) is not None else "standby",
    }
