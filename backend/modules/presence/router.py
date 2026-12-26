# SPDX-License-Identifier: LicenseRef-ABPM
"""API obecności: podgląd, puls i wyjście."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from fastapi import Path as PathParam
from sqlalchemy.ext.asyncio import AsyncSession

from app.deps import db_session
from modules.identity import Principal
from modules.identity.deps import current_user
from modules.presence import service

router = APIRouter(prefix="/presence", tags=["presence"])

_Kind = PathParam(max_length=24)
_Id = PathParam(max_length=36)


@router.get("/{kind}/{element_id}")
async def watching(
    kind: str = _Kind,
    element_id: str = _Id,
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Kto pracuje nad elementem, bez zgłaszania siebie (samo otwarcie zadania to jeszcze nie praca)."""
    return {"others": await service.look(s, p, kind, element_id)}


@router.put("/{kind}/{element_id}")
async def heartbeat(
    kind: str = _Kind,
    element_id: str = _Id,
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    found = await service.heartbeat(s, p, kind, element_id)
    await s.commit()
    return {"others": found}


@router.delete("/{kind}/{element_id}", status_code=204)
async def leave(
    kind: str = _Kind,
    element_id: str = _Id,
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> None:
    await service.leave(s, p, kind, element_id)
    await s.commit()
