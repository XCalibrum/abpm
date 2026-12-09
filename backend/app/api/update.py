# SPDX-License-Identifier: LicenseRef-ABPM
"""Aktualizacja aplikacji z GitHuba: sprawdzenie wersji i pobranie nowej (tylko ``settings.manage``)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app import updates
from app.deps import client_ip, db_session, get_container
from modules import audit
from modules.identity import Permission, Principal
from modules.identity.deps import require

router = APIRouter(prefix="/update", tags=["update"])


@router.get("")
async def check_update(
    request: Request, _: Principal = Depends(require(Permission.SETTINGS_MANAGE))
) -> dict[str, Any]:
    return await updates.check(get_container(request).settings)


@router.post("")
async def apply_update(
    request: Request,
    p: Principal = Depends(require(Permission.SETTINGS_MANAGE)),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    result = await updates.apply(get_container(request).settings)
    audit.record(
        s,
        action="app.update",
        actor_type=audit.ActorType.USER,
        actor_id=p.user_id,
        target_type="app",
        data={"from": result["from"], "to": result["to"], "files": result["files"]},
        ip=client_ip(request),
    )
    await s.commit()
    return result
