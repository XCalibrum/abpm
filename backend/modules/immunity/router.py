# SPDX-License-Identifier: LicenseRef-ABPM
"""API raportu pochodzenia: zbiorczo i dla jednego przebiegu (dostęp jak do samych przebiegów)."""

from __future__ import annotations

import hmac
from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.crypto import shell_hook_key
from app.core.errors import Forbidden, NotFound
from app.deps import db_session, get_container
from modules import engine, runtime
from modules.identity import Principal
from modules.identity.deps import current_user
from modules.immunity import deletes, service

router = APIRouter(tags=["immunity"])


class DecisionIn(BaseModel):
    approve: bool


@router.get("/immunity/report")
async def foreign_control_report(
    days: int = 30,
    limit: int = 25,
    offset: int = 0,
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Obca wartość steruje narzędziem w tych procesach. Tylko przebiegi, które osoba może otworzyć."""
    return await service.report(s, me, days=days, limit=limit, offset=offset)


@router.get("/immunity/holds")
async def waiting_calls(
    limit: int = 25,
    offset: int = 0,
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Wywołania wstrzymane przez barierę, które czekają na człowieka."""
    return await service.waiting(s, me, limit=limit, offset=offset)


@router.post("/immunity/holds/{hold_id}")
async def decide_waiting_call(
    hold_id: str,
    body: DecisionIn,
    request: Request,
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    out = await service.decide_hold(s, me, hold_id, body.approve)
    await s.commit()
    if out["kind"] == deletes.KIND and body.approve:
        for _, text in await deletes.execute(get_container(request).db.sessionmaker, [hold_id]):
            out = {**out, "status": "done", "outcome": text}
    return out


class ShellIn(BaseModel):
    tool_name: str
    tool_input: dict[str, Any] = {}


@router.post("/immunity/shell/{run_id}")
async def shell_hook(run_id: str, key: str, body: ShellIn, request: Request) -> dict[str, Any]:
    """Hak Claude CLI przed narzędziem poza bramą. Bez logowania: ``key`` pozwala tylko zapytać o ten przebieg."""
    container = get_container(request)
    expected = shell_hook_key(container.settings.resolved_secret_key(), run_id)
    if not hmac.compare_digest(key.encode(), expected.encode()):
        raise Forbidden("Niepoprawny klucz.")
    watch = container.runs.services.watch
    assert isinstance(watch, service.Watch)
    refusal = await watch.shell_call(run_id, body.tool_name, body.tool_input)
    return {"allow": not refusal, "message": refusal}


@router.get("/process-runs/{run_id}/taint")
async def process_run_taint(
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
    return {**page, "labels": engine.provenance.summary(run.state or {})}


@router.get("/runs/{run_id}/taint")
async def agent_run_taint(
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
    mark = runtime.provenance.of_run(run)
    return {**page, "label": mark.to_dict() if mark is not None else None}
