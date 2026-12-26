# SPDX-License-Identifier: LicenseRef-ABPM
"""API bliźniaka: próba procesu w zamkniętym świecie (bez ekranu w UI, to etap 4 planu)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import AwareDatetime, BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.deps import db_session, get_container
from app.wiring import Container
from modules import human
from modules.identity import Permission, Principal
from modules.identity.deps import require

router = APIRouter(prefix="/twin/worlds", tags=["twin"])
run_perm = require(Permission.PROCESS_RUN)


class RecordRef(BaseModel):
    object_id: str = Field(min_length=1, max_length=36)
    record_id: str = Field(min_length=1, max_length=36)


class WorldIn(BaseModel):
    process_id: str = Field(min_length=1, max_length=36)
    name: str = Field(default="", max_length=160)
    input: str = Field(default="", max_length=100_000)
    #: wartości parametrów wejściowych procesu
    values: dict[str, Any] = Field(default_factory=dict)
    records: list[RecordRef] = Field(default_factory=list, max_length=20)
    #: początek na wirtualnym zegarze, domyślnie teraz
    at: AwareDatetime | None = None
    #: zacznij mimo kroków, których bliźniak nie wykona
    partial: bool = False


class AnswerIn(BaseModel):
    decision: human.Decision = "approve"
    text: str = Field(default="", max_length=20_000)
    values: dict[str, Any] = Field(default_factory=dict)


async def _view(s: AsyncSession, c: Container, p: Principal, world_id: str) -> dict[str, Any]:
    row = await c.twins.get(s, p, world_id)
    return await c.twins.view(s, row, records=p.can(Permission.RECORD_VIEW))


@router.post("", status_code=201)
async def start_world(
    body: WorldIn,
    p: Principal = Depends(run_perm),
    s: AsyncSession = Depends(db_session),
    c: Container = Depends(get_container),
) -> dict[str, Any]:
    if body.records:
        p.require(Permission.RECORD_VIEW)
    at: datetime | None = body.at
    row = await c.twins.start(
        s,
        p,
        body.process_id,
        name=body.name,
        input_text=body.input,
        values=body.values,
        records=[(r.object_id, r.record_id) for r in body.records],
        at=at,
        partial=body.partial,
    )
    return await _view(s, c, p, row.id)


@router.get("")
async def list_worlds(
    limit: int = 50,
    offset: int = 0,
    p: Principal = Depends(run_perm),
    s: AsyncSession = Depends(db_session),
    c: Container = Depends(get_container),
) -> dict[str, Any]:
    return await c.twins.listing(s, p, limit=limit, offset=offset)


@router.get("/{world_id}")
async def get_world(
    world_id: str,
    p: Principal = Depends(run_perm),
    s: AsyncSession = Depends(db_session),
    c: Container = Depends(get_container),
) -> dict[str, Any]:
    return await _view(s, c, p, world_id)


@router.post("/{world_id}/tasks/{task_id}/complete")
async def answer_task(
    world_id: str,
    task_id: str,
    body: AnswerIn,
    p: Principal = Depends(run_perm),
    s: AsyncSession = Depends(db_session),
    c: Container = Depends(get_container),
) -> dict[str, Any]:
    """Osoba prowadząca próbę odpowiada za każdego, komu proces przydzielił zadanie."""
    await c.twins.answer(
        s, p, world_id, task_id, decision=body.decision, text=body.text, values=body.values
    )
    return await _view(s, c, p, world_id)


@router.post("/{world_id}/advance")
async def advance_clock(
    world_id: str,
    p: Principal = Depends(run_perm),
    s: AsyncSession = Depends(db_session),
    c: Container = Depends(get_container),
) -> dict[str, Any]:
    """Przesuwa zegar do najbliższego terminu. ``moved``: czy było na co czekać."""
    moved = await c.twins.advance_clock(s, p, world_id)
    return {**await _view(s, c, p, world_id), "moved": moved}


@router.post("/{world_id}/cancel")
async def cancel_world(
    world_id: str,
    p: Principal = Depends(run_perm),
    s: AsyncSession = Depends(db_session),
    c: Container = Depends(get_container),
) -> dict[str, Any]:
    await c.twins.cancel(s, p, world_id)
    return await _view(s, c, p, world_id)


@router.delete("/{world_id}", status_code=204)
async def delete_world(
    world_id: str,
    p: Principal = Depends(run_perm),
    s: AsyncSession = Depends(db_session),
    c: Container = Depends(get_container),
) -> None:
    await c.twins.delete(s, p, world_id)
