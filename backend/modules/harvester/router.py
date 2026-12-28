# SPDX-License-Identifier: LicenseRef-ABPM
"""API agenta powiązań: historia zadań dla osoby, która zarządza ustawieniami."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.deps import db_session, get_container, page_params
from modules.identity import Permission, Principal
from modules.identity.deps import require

router = APIRouter(prefix="/knowledge-agent", tags=["harvester"])


@router.get("/jobs")
async def list_jobs(
    request: Request,
    limit: int = 10,
    offset: int = 0,
    _: Principal = Depends(require(Permission.SETTINGS_MANAGE)),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    limit, offset = page_params(limit, offset)
    items, total = await get_container(request).harvester.jobs(s, limit, offset)
    return {"items": items, "total": total}
