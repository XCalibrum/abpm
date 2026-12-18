# SPDX-License-Identifier: LicenseRef-ABPM
"""API komentarzy: widzą je i dodają osoby z dostępem do elementu, zmienia i usuwa tylko autor."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.deps import db_session
from modules import human, sharing
from modules.comments import service
from modules.identity import Principal
from modules.identity.deps import current_user

router = APIRouter(prefix="/comments", tags=["comments"])


async def _ensure_view(s: AsyncSession, p: Principal, kind: str, item_id: str) -> None:
    """Wynik zadania nie jest udostępnianym elementem: widzi go właściciel albo administrator (inaczej 404)."""
    if kind == "result":
        await human.get_result(s, p, item_id)
        return
    await sharing.ensure_view(s, p, kind, item_id)


class BodyIn(BaseModel):
    body: str = Field(max_length=service.MAX_BODY * 3)


@router.get("/{kind}/{item_id}")
async def list_comments(
    kind: str,
    item_id: str,
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> list[dict[str, Any]]:
    await _ensure_view(s, p, kind, item_id)
    return await service.list_comments(s, p, kind, item_id)


@router.post("/{kind}/{item_id}", status_code=201)
async def add_comment(
    kind: str,
    item_id: str,
    body: BodyIn,
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    await _ensure_view(s, p, kind, item_id)
    made = await service.add(s, p, kind, item_id, body.body)
    await s.commit()
    return made


@router.put("/{kind}/{item_id}/{comment_id}")
async def edit_comment(
    kind: str,
    item_id: str,
    comment_id: str,
    body: BodyIn,
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    await _ensure_view(s, p, kind, item_id)
    made = await service.edit(s, p, kind, item_id, comment_id, body.body)
    await s.commit()
    return made


@router.delete("/{kind}/{item_id}/{comment_id}", status_code=204)
async def delete_comment(
    kind: str,
    item_id: str,
    comment_id: str,
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> Response:
    await _ensure_view(s, p, kind, item_id)
    await service.remove(s, p, kind, item_id, comment_id)
    await s.commit()
    return Response(status_code=204)
