# SPDX-License-Identifier: LicenseRef-ABPM
"""API kompilatora: tylko osoba, która może edytować proces."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.deps import db_session
from modules.compiler import service
from modules.identity import Permission, Principal
from modules.identity.deps import require

router = APIRouter(prefix="/compiler", tags=["compiler"])
manage = require(Permission.PROCESS_MANAGE)


@router.get("/processes/{process_id}")
async def programs(
    process_id: str, me: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    return await service.report(s, me, process_id)


class ActiveIn(BaseModel):
    active: bool


@router.put("/programs/{program_id}", status_code=204)
async def set_active(
    program_id: str,
    body: ActiveIn,
    me: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> None:
    await service.set_active(s, me, program_id, body.active)
    await s.commit()


@router.delete("/programs/{program_id}", status_code=204)
async def remove(
    program_id: str, me: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> None:
    await service.remove_program(s, me, program_id)
    await s.commit()
