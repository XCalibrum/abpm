# SPDX-License-Identifier: LicenseRef-ABPM
"""API grup zadań: lista, podgląd spraw i odpowiedź zbiorcza."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.deps import db_session, get_container
from app.wiring import Container
from modules.attention import service
from modules.human import Decision
from modules.identity import Permission, Principal
from modules.identity.deps import current_user, require

router = APIRouter(prefix="/attention", tags=["attention"])
work = require(Permission.TASK_WORK)


class AnswerIn(BaseModel):
    #: sprawy, które człowiek widział i zaznaczył (zadania spoza listy zostają otwarte)
    task_ids: list[Annotated[str, Field(max_length=36)]] = Field(
        min_length=1, max_length=service.MAX_BATCH
    )
    decision: Decision
    text: str = Field(default="", max_length=20_000)


@router.get("/groups")
async def list_groups(
    p: Principal = Depends(current_user), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    return {"items": await service.list_groups(s, p)}


@router.get("/groups/{key}")
async def get_group(
    key: str,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
    p: Principal = Depends(work),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    return await service.get_group(s, p, key, limit=limit, offset=offset)


@router.post("/groups/{key}/answer")
async def answer(
    key: str,
    body: AnswerIn,
    p: Principal = Depends(work),
    s: AsyncSession = Depends(db_session),
    c: Container = Depends(get_container),
) -> dict[str, Any]:
    return await service.answer(
        s,
        p,
        key,
        body.task_ids,
        decision=body.decision,
        text=body.text,
        listeners=c.task_listeners,
    )
