# SPDX-License-Identifier: LicenseRef-ABPM
"""Aktualizacja aplikacji: sprawdzenie wersji (``settings.manage``), instalacja z GitHuba albo z pliku ZIP.

Instalacja uruchamia nowy kod na serwerze, więc wymaga ``server.execute`` (administrator).
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, Depends, Request, UploadFile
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


@router.get("/status")
async def update_status(
    request: Request, _: Principal = Depends(require(Permission.SETTINGS_MANAGE))
) -> dict[str, Any]:
    return updates.status(get_container(request).settings)


@router.post("")
async def apply_update(
    request: Request,
    p: Principal = Depends(require(Permission.SERVER_EXECUTE)),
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


async def _chunks(file: UploadFile) -> AsyncIterator[bytes]:
    while chunk := await file.read(1024 * 1024):
        yield chunk


@router.post("/archive", status_code=202)
async def apply_archive(
    request: Request,
    file: UploadFile,
    p: Principal = Depends(require(Permission.SERVER_EXECUTE)),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Aktualizacja z pliku ZIP (paczka offline). Instalator zatrzyma aplikację i uruchomi nową wersję."""
    result = await updates.apply_archive(get_container(request).settings, _chunks(file))
    audit.record(
        s,
        action="app.update_archive",
        actor_type=audit.ActorType.USER,
        actor_id=p.user_id,
        target_type="app",
        data={"bytes": result["bytes"]},
        ip=client_ip(request),
    )
    await s.commit()
    return result
