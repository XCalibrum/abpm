# SPDX-License-Identifier: LicenseRef-ABPM
"""Autostart aplikacji po restarcie komputera: stan (``settings.manage``) i zmiana (``server.execute``)."""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app import autostart
from app.deps import client_ip, db_session
from modules import audit
from modules.identity import Permission, Principal
from modules.identity.deps import require

router = APIRouter(prefix="/autostart", tags=["autostart"])


class AutostartBody(BaseModel):
    enabled: bool


@router.get("")
async def get_autostart(
    _: Principal = Depends(require(Permission.SETTINGS_MANAGE)),
) -> dict[str, Any]:
    return await asyncio.to_thread(autostart.status)


@router.put("")
async def put_autostart(
    body: AutostartBody,
    request: Request,
    p: Principal = Depends(require(Permission.SERVER_EXECUTE)),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    result = await asyncio.to_thread(autostart.change, body.enabled)
    audit.record(
        s,
        action="app.autostart",
        actor_type=audit.ActorType.USER,
        actor_id=p.user_id,
        target_type="app",
        data={"enabled": result["enabled"], "kind": result["kind"]},
        ip=client_ip(request),
    )
    await s.commit()
    return result
