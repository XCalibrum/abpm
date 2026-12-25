# SPDX-License-Identifier: LicenseRef-ABPM
"""API dziennika skutków: lista dla przebiegu procesu albo agenta (dostęp jak do samego przebiegu)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFound
from app.deps import db_session
from modules import engine, runtime
from modules.effects import service
from modules.identity import Principal
from modules.identity.deps import current_user

router = APIRouter(tags=["effects"])


@router.get("/process-runs/{run_id}/effects")
async def process_run_effects(
    run_id: str,
    limit: int = 50,
    offset: int = 0,
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    run = await s.get(engine.ProcessRun, run_id)
    if run is None:
        raise NotFound("przebieg procesu", run_id)
    await engine.visibility.ensure(s, me, run)
    return await service.for_process_run(s, run_id, limit=limit, offset=offset)


@router.get("/runs/{run_id}/effects")
async def agent_run_effects(
    run_id: str,
    limit: int = 50,
    offset: int = 0,
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    run = await s.get(runtime.AgentRun, run_id)
    if run is None:
        raise NotFound("uruchomienie", run_id)
    await runtime.visibility.ensure(s, me, run)
    return await service.for_agent_run(s, run_id, limit=limit, offset=offset)
