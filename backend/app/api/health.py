# SPDX-License-Identifier: LicenseRef-ABPM
"""Healthcheck (bez danych wrażliwych)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request, Response
from sqlalchemy import func, select, text

from app.about import about
from app.deps import get_container
from app.version import VERSION
from modules.runtime import ACTIVE, AgentRun

router = APIRouter(tags=["health"])


@router.get("/about")
async def about_app() -> dict[str, Any]:
    """Wersja i licencja, bez danych instalacji."""
    return about()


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
