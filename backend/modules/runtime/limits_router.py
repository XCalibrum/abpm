# SPDX-License-Identifier: LicenseRef-ABPM
"""API limitów tokenów: ustawianie przez administratora, podgląd własnego zużycia przez każdego."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import DomainError, NotFound
from app.deps import db_session
from modules import audit
from modules.identity import Permission, Principal, User
from modules.identity.deps import current_user, require
from modules.runtime import limits
from modules.runtime.models import TokenLimit

router = APIRouter(prefix="/limits", tags=["limits"])
manage = require(Permission.SETTINGS_MANAGE)


class LimitIn(BaseModel):
    scope: Literal["user", "system"]
    #: tylko dla ``user``: puste = limit domyślny każdego użytkownika
    user_id: str | None = Field(default=None, max_length=36)
    runtime: Literal["claude-cli", "copilot-cli", "cursor-cli", "openai-compatible"] | None = None
    period: Literal["day", "month"]
    max_tokens: int = Field(ge=1, le=10_000_000_000)


@router.get("")
async def list_limits(
    _: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    rows = list(await s.scalars(select(TokenLimit).order_by(TokenLimit.created_at)))
    names = {
        uid: name
        for uid, name in await s.execute(
            select(User.id, User.display_name).where(
                User.id.in_([r.user_id for r in rows if r.user_id])
            )
        )
    }
    items = []
    for r in rows:
        spent = None
        if r.scope == "system" or r.user_id:
            spent = await limits.used(
                s, scope=r.scope, user_id=r.user_id, runtime=r.runtime, period=r.period
            )
        items.append(
            {
                "id": r.id,
                "scope": r.scope,
                "user_id": r.user_id,
                "user_name": names.get(r.user_id or ""),
                "runtime": r.runtime,
                "period": r.period,
                "max_tokens": r.max_tokens,
                "used": spent,
            }
        )
    return {"enabled": await limits.enabled(s), "items": items}


@router.put("")
async def put_limit(
    body: LimitIn, p: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    user_id = body.user_id if body.scope == "user" else None
    if user_id is not None and await s.get(User, user_id) is None:
        raise NotFound("użytkownik", user_id)
    row = await s.scalar(
        select(TokenLimit).where(
            TokenLimit.scope == body.scope,
            TokenLimit.user_id.is_(None) if user_id is None else TokenLimit.user_id == user_id,
            TokenLimit.runtime.is_(None)
            if body.runtime is None
            else TokenLimit.runtime == body.runtime,
            TokenLimit.period == body.period,
        )
    )
    if row is None:
        row = TokenLimit(
            scope=body.scope,
            user_id=user_id,
            runtime=body.runtime,
            period=body.period,
            max_tokens=body.max_tokens,
        )
        s.add(row)
    row.max_tokens = body.max_tokens
    audit.record(
        s,
        action="limits.set",
        actor_type=audit.ActorType.USER,
        actor_id=p.user_id,
        target_type="token_limit",
        target_id=user_id or body.scope,
        data=body.model_dump(),
    )
    await s.commit()
    return {"id": row.id}


@router.delete("/{limit_id}", status_code=204)
async def delete_limit(
    limit_id: str, p: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> None:
    row = await s.get(TokenLimit, limit_id)
    if row is None:
        raise DomainError("not_found", "Nie znaleziono limitu.", status_code=404)
    audit.record(
        s,
        action="limits.delete",
        actor_type=audit.ActorType.USER,
        actor_id=p.user_id,
        target_type="token_limit",
        target_id=row.user_id or row.scope,
        data={"scope": row.scope, "runtime": row.runtime, "period": row.period},
    )
    await s.delete(row)
    await s.commit()


@router.get("/me")
async def my_limits(
    p: Principal = Depends(current_user), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    """Limity obowiązujące zalogowanego użytkownika wraz ze zużyciem."""
    return {
        "enabled": await limits.enabled(s),
        "items": await limits.status_for(s, scope="user", user_id=p.user_id),
    }
