# SPDX-License-Identifier: LicenseRef-ABPM
"""API: elementy utworzone przez przewodnika w rozmowie (panel „Utworzone w tej rozmowie”)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFound
from app.deps import db_session
from modules import chat
from modules.builder.session import items_of
from modules.identity import Principal
from modules.identity.deps import current_user

router = APIRouter(tags=["builder"])


@router.get("/conversations/{conv_id}/builder-items")
async def builder_items(
    conv_id: str, p: Principal = Depends(current_user), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    """Rejestr rozmowy (bez usuniętych). Tylko właściciel rozmowy, cudza rozmowa daje 404."""
    conv = await chat.get(s, conv_id)
    if conv.owner_id != p.user_id:
        raise NotFound("rozmowa", conv_id)
    return {"items": await items_of(s, conv.id)}
