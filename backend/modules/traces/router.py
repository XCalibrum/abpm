# SPDX-License-Identifier: LicenseRef-ABPM
"""API śladów: licznik trafień operacji usługi (dostęp jak do samej usługi). Treści śladów API nie oddaje."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.deps import db_session
from modules import services
from modules.identity import Permission, Principal, access
from modules.identity.deps import require
from modules.traces import service

router = APIRouter(tags=["traces"])


@router.get("/services/{service_id}/traces")
async def service_traces(
    service_id: str,
    me: Principal = Depends(require(Permission.SERVICE_VIEW)),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    access.ensure_view(me, await services.get(s, service_id), "usługa")
    return {"items": await service.counters(s, service_id)}
