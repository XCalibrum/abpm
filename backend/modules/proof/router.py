# SPDX-License-Identifier: LicenseRef-ABPM
"""API raportu z dowodu: tylko odczyt, dostęp taki sam jak do podglądu przebiegu (cudzy = 404)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.deps import db_session, get_container
from app.wiring import Container
from modules import engine, runtime
from modules.identity import Principal
from modules.identity.deps import current_user
from modules.proof import service

router = APIRouter(prefix="/proof", tags=["proof"])


@router.get("/runs/{run_id}")
async def agent_run_report(
    run_id: str,
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
    c: Container = Depends(get_container),
) -> dict[str, Any]:
    """Wyroki na twierdzenia i gołe twierdzenia w wyniku uruchomienia agenta."""
    run = await runtime.visibility.ensure(s, me, await c.runs.get(s, run_id))
    return await service.run_report(s, run)


@router.get("/process-runs/{run_id}")
async def process_run_report(
    run_id: str,
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
    c: Container = Depends(get_container),
) -> dict[str, Any]:
    """Ten sam raport dla wszystkich kroków przebiegu procesu, które wykonał agent."""
    run = await engine.visibility.ensure(s, me, await c.engine.get(s, run_id))
    return await service.process_report(s, run.id)
