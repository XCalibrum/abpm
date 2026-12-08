# SPDX-License-Identifier: LicenseRef-ABPM
"""API asystenta napraw: sprawy do odczytu. Decyzje człowieka idą zadaniami (``/api/tasks``)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.deps import db_session, get_container
from app.wiring import Container
from modules.identity import Permission, Principal
from modules.identity.deps import require
from modules.repair import service

router = APIRouter(prefix="/repair", tags=["repair"])
view = require(Permission.PROCESS_RUN)


@router.get("/cases")
async def list_cases(
    all: bool = False,
    run_id: str | None = None,
    no_run: bool = False,
    _: Principal = Depends(view),
    s: AsyncSession = Depends(db_session),
    c: Container = Depends(get_container),
) -> dict[str, Any]:
    return {
        "items": [
            service.to_dict(x)
            for x in await c.repair.list(s, open_only=not all, run_id=run_id, no_run=no_run)
        ]
    }


@router.get("/cases/{case_id}")
async def get_case(
    case_id: str,
    _: Principal = Depends(view),
    s: AsyncSession = Depends(db_session),
    c: Container = Depends(get_container),
) -> dict[str, Any]:
    return service.to_dict(await c.repair.get(s, case_id))
