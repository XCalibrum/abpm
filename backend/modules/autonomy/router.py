# SPDX-License-Identifier: LicenseRef-ABPM
"""API raportu zgodności: tylko osoba, która może edytować proces. Pojedynczych przewidywań nie oddaje."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Issue, ValidationFailed
from app.deps import db_session
from modules.autonomy import service
from modules.autonomy.report import DEFAULT_TARGET, TARGETS
from modules.identity import Permission, Principal
from modules.identity.deps import require

router = APIRouter(prefix="/autonomy", tags=["autonomy"])
manage = require(Permission.PROCESS_MANAGE)


@router.get("/processes/{process_id}")
async def agreement_report(
    process_id: str,
    target: float = DEFAULT_TARGET,
    me: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    if target not in TARGETS:
        message = "Wybierz próg 0.9, 0.95 albo 0.99."
        raise ValidationFailed(message, [Issue("autonomy.target", message, "target")])
    return await service.report(s, me, process_id, target=target)


class RequiredIn(BaseModel):
    required: bool


@router.put("/processes/{process_id}/steps/{step_id}", status_code=204)
async def set_required(
    process_id: str,
    step_id: str,
    body: RequiredIn,
    me: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> None:
    await service.set_required(s, me, process_id, step_id, body.required)
    await s.commit()
