# SPDX-License-Identifier: LicenseRef-ABPM
"""API asystenta napraw: sprawy do odczytu. Decyzje człowieka idą zadaniami (``/api/tasks``)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.deps import db_session, get_container
from app.wiring import Container
from modules.identity import Permission, Principal
from modules.identity.deps import require
from modules.repair import doctor, service

router = APIRouter(prefix="/repair", tags=["repair"])
view = require(Permission.PROCESS_RUN)


@router.get("/cases")
async def list_cases(
    all: bool = False,
    run_id: str | None = None,
    no_run: bool = False,
    limit: int = Query(default=200, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user: Principal = Depends(view),
    s: AsyncSession = Depends(db_session),
    c: Container = Depends(get_container),
) -> dict[str, Any]:
    cases = await c.repair.list(
        s,
        open_only=not all,
        viewer=user,
        run_id=run_id,
        no_run=no_run,
        limit=limit,
        offset=offset,
    )
    total = await c.repair.count(s, open_only=not all, viewer=user, run_id=run_id, no_run=no_run)
    return {"items": [service.to_dict(x) for x in cases], "total": total}


@router.get("/cases/{case_id}")
async def get_case(
    case_id: str,
    user: Principal = Depends(view),
    s: AsyncSession = Depends(db_session),
    c: Container = Depends(get_container),
) -> dict[str, Any]:
    return service.to_dict(await c.repair.get(s, case_id, user))


manage = require(Permission.PROCESS_MANAGE)


@router.get("/doctor")
async def doctor_ready(
    user: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    """Procesy, przy których lista pokazuje Doktora."""
    return {"items": await doctor.ready_ids(s, user)}


@router.get("/doctor/{process_id}")
async def doctor_view(
    process_id: str, user: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    return await doctor.view(s, user, process_id)


@router.post("/doctor/{process_id}/analyse")
async def doctor_analyse(
    process_id: str,
    user: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
    c: Container = Depends(get_container),
) -> dict[str, Any]:
    await doctor.start(c.repair, s, user, process_id)
    return await doctor.view(s, user, process_id)


@router.post("/doctor/{process_id}/verify")
async def doctor_verify(
    process_id: str,
    user: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
    c: Container = Depends(get_container),
) -> dict[str, Any]:
    await doctor.verify(c.repair, s, user, process_id)
    return await doctor.view(s, user, process_id)


@router.post("/doctor/{process_id}/apply")
async def doctor_apply(
    process_id: str,
    user: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
    c: Container = Depends(get_container),
) -> dict[str, Any]:
    await doctor.apply(c.repair, s, user, process_id)
    return await doctor.view(s, user, process_id)


@router.post("/doctor/{process_id}/dismiss")
async def doctor_dismiss(
    process_id: str, user: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    await doctor.dismiss(s, user, process_id)
    return await doctor.view(s, user, process_id)
