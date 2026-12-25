# SPDX-License-Identifier: LicenseRef-ABPM
"""API: elementy utworzone przez przewodnika w rozmowie (panel „Utworzone w tej rozmowie”)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFound
from app.deps import db_session
from modules import chat
from modules.builder import process_chat
from modules.builder.session import items_of
from modules.identity import Permission, Principal
from modules.identity.deps import current_user, require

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


class ProcessChatIn(BaseModel):
    agent_id: str = Field(min_length=1, max_length=36)
    #: nowa rozmowa zamiast ostatniej
    fresh: bool = False


@router.get("/processes/{process_id}/assistant")
async def process_assistant(
    process_id: str, p: Principal = Depends(current_user), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    """Agent czatu w edytorze procesu (``agent = null`` = bez czatu) i czy właśnie pracuje."""
    return await process_chat.overview(s, p, process_id)


@router.get("/processes/{process_id}/assistant/agents")
async def process_assistant_agents(
    process_id: str,
    q: str = Query(default="", max_length=100),
    ids: str = Query(default="", max_length=8000),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Agenci, którzy mogą zmieniać szkic z czatu (okno wyboru)."""
    return await process_chat.agent_page(s, p, process_id, q=q, ids=ids, limit=limit, offset=offset)


@router.post("/processes/{process_id}/assistant")
async def open_process_assistant(
    process_id: str,
    body: ProcessChatIn,
    p: Principal = Depends(require(Permission.PROCESS_MANAGE)),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Rozmowa o otwartym procesie (ostatnia albo nowa). Wiadomości idą zwykłym API rozmów."""
    p.require(Permission.AGENT_RUN)
    conv = await process_chat.open_conversation(s, p, process_id, body.agent_id, fresh=body.fresh)
    await s.commit()
    return await chat.detail(s, conv)
