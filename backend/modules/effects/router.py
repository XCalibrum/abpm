# SPDX-License-Identifier: LicenseRef-ABPM
"""API dziennika skutków i poczekalni. Lista ma dostęp jak sam przebieg, a zatrzymanie i rozstrzygnięcie jak jego
przerwanie: właściciel procesu, osoba prowadząca przebieg i administrator."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFound
from app.deps import db_session, get_container
from app.wiring import Container
from modules import engine, runtime
from modules.effects import service
from modules.identity import Principal
from modules.identity.deps import current_user

router = APIRouter(tags=["effects"])


class ResolveIn(BaseModel):
    #: czy skutek zaszedł po drugiej stronie
    happened: bool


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
    page = await service.for_process_run(s, run_id, limit=limit, offset=offset)
    page["can_decide"] = await engine.visibility.can_access(s, me, run, edit=True)
    return page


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
    page = await service.for_agent_run(s, run_id, limit=limit, offset=offset)
    page["can_decide"] = await runtime.visibility.can_access(s, me, run, edit=True)
    return page


@router.get("/effects/waiting")
async def waiting_effects(
    limit: int = 50,
    offset: int = 0,
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Poczekalnia osoby: skutki do zatrzymania albo rozstrzygnięcia, także z rozmów, które nie mają ekranu przebiegu."""
    return await service.list_waiting(s, me, unclear=True, limit=limit, offset=offset)


@router.post("/effects/{effect_id}/stop")
async def stop_effect(
    effect_id: str,
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
    c: Container = Depends(get_container),
) -> dict[str, Any]:
    """Zatrzymuje skutek, który czeka w poczekalni. 409, gdy zdążył wyjść."""
    effect = await service.get_editable(s, me, effect_id)
    await c.waiting.stop(s, effect, me)
    return service.to_dict(effect)


@router.post("/effects/{effect_id}/resolve")
async def resolve_effect(
    effect_id: str,
    body: ResolveIn,
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
    c: Container = Depends(get_container),
) -> dict[str, Any]:
    """Człowiek rozstrzyga skutek niepewny. Nic nie jest wysyłane ponownie."""
    effect = await service.get_editable(s, me, effect_id)
    await c.waiting.resolve(s, effect, me, body.happened)
    return service.to_dict(effect)
