# SPDX-License-Identifier: LicenseRef-ABPM
"""API komend lokalnych: lista dla wszystkich (bez szczegółów uruchomienia), zmiany tylko administrator."""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.deps import db_session
from modules.identity import Permission, Principal
from modules.identity.deps import current_user, require
from modules.local_commands import browse, runner, service

router = APIRouter(prefix="/local-commands", tags=["local_commands"])


class TestBody(BaseModel):
    params: dict[str, Any] = Field(default_factory=dict)


@router.get("")
async def list_commands(
    q: str = "",
    ids: str = "",
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Lista w formacie okna wyboru (``q``, ``ids``, ``limit``, ``offset`` → ``items``, ``total``)."""
    admin = p.can(Permission.COMMAND_MANAGE)
    items = await service.list_commands(s, only_enabled=not admin)
    wanted = {i for i in ids.split(",") if i}
    needle = q.strip().lower()
    items = [
        c
        for c in items
        if (not wanted or c.id in wanted)
        and (
            not needle
            or needle in c.name.lower()
            or needle in c.id
            or needle in c.description.lower()
        )
    ]
    page = items[offset : offset + limit]
    return {
        "can_manage": admin,
        "total": len(items),
        "items": [c.model_dump() if admin else c.public() for c in page],
    }


@router.get("/browse")
async def browse_disk(
    folder: str = Query(default="", max_length=400),
    q: str = Query(default="", max_length=200),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _: Principal = Depends(require(Permission.COMMAND_MANAGE)),
) -> dict[str, Any]:
    """Dysk serwera dla pola „Program”: foldery i programy (tylko administrator)."""
    return await asyncio.to_thread(browse.browse, folder, q, limit, offset)


@router.post("", status_code=201)
async def create_command(
    body: dict[str, Any],
    p: Principal = Depends(require(Permission.COMMAND_MANAGE)),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    spec = service.parse(body)
    saved = await service.save(s, spec, create=True, user_id=p.user_id, username=p.username)
    return saved.model_dump()


@router.put("/{command_id}")
async def update_command(
    command_id: str,
    body: dict[str, Any],
    p: Principal = Depends(require(Permission.COMMAND_MANAGE)),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    spec = service.parse(body, command_id=command_id)
    saved = await service.save(s, spec, create=False, user_id=p.user_id, username=p.username)
    return saved.model_dump()


@router.delete("/{command_id}", status_code=204)
async def delete_command(
    command_id: str,
    p: Principal = Depends(require(Permission.COMMAND_MANAGE)),
    s: AsyncSession = Depends(db_session),
) -> None:
    await service.delete(s, command_id, user_id=p.user_id)


@router.post("/{command_id}/test")
async def test_command(
    command_id: str,
    body: TestBody,
    _: Principal = Depends(require(Permission.COMMAND_MANAGE)),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Próbne uruchomienie przez administratora (nie wymaga włączenia komendy)."""
    cmd = (await service.get(s, command_id)).model_copy(update={"enabled": True})
    await s.close()
    result = await runner.run(cmd, body.params)
    return {
        "exit_code": result.exit_code,
        "output": result.output,
        "duration_ms": result.duration_ms,
        "timed_out": result.timed_out,
        "truncated": result.truncated,
    }
