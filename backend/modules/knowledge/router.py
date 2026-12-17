# SPDX-License-Identifier: LicenseRef-ABPM
"""API pamięci agenta: podgląd (na czym pracował, jak rozwiązał), notatka, usunięcie, wyczyszczenie."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.deps import db_session
from modules import agents
from modules.identity import Permission, Principal
from modules.identity.deps import current_user, require
from modules.knowledge import service

router = APIRouter(tags=["knowledge"])
manage = require(Permission.AGENT_MANAGE)


class NoteIn(BaseModel):
    text: str = Field(min_length=1, max_length=service.MAX_TEXT)
    title: str = Field(default="", max_length=200)


@router.get("/agents/{agent_id}/memory")
async def list_memory(
    agent_id: str,
    q: str = "",
    limit: int = 30,
    cursor: str | None = None,
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    # pamięć widzi ten, kto widzi agenta, a zmienia tylko ten, kto może go edytować
    await agents.get_for(s, p, agent_id)
    items, total, nxt = await service.list_items(s, agent_id, query=q, limit=limit, cursor=cursor)
    return {"items": [service.to_dict(i) for i in items], "total": total, "next_cursor": nxt}


@router.post("/agents/{agent_id}/memory", status_code=201)
async def add_note(
    agent_id: str,
    body: NoteIn,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    agent = await agents.get_for(s, p, agent_id, edit=True)
    spec = agents.AgentSpec.model_validate(agent.spec)
    item = await service.remember(
        s,
        agent_id=agent_id,
        owner_id=p.user_id,
        text=body.text,
        title=body.title,
        anonymize=spec.anonymize,
    )
    await s.commit()
    return service.to_dict(item)


@router.delete("/agents/{agent_id}/memory/{item_id}", status_code=204)
async def delete_memory_item(
    agent_id: str,
    item_id: str,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> None:
    await agents.get_for(s, p, agent_id, edit=True)
    await service.delete_item(s, agent_id, item_id)
    await s.commit()


@router.delete("/agents/{agent_id}/memory", status_code=204)
async def clear_memory(
    agent_id: str, p: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> None:
    await agents.get_for(s, p, agent_id, edit=True)
    await service.clear(s, agent_id)
    await s.commit()
