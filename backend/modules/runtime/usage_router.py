# SPDX-License-Identifier: LicenseRef-ABPM
"""API statystyk zużycia AI: tylko administrator (to samo uprawnienie co Ustawienia i limity tokenów)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import listing
from app.core.errors import DomainError
from app.deps import db_session, page_params
from modules.identity import Permission, Principal
from modules.identity.deps import require
from modules.runtime import usage_stats
from modules.runtime.usage import SOURCES

router = APIRouter(prefix="/usage", tags=["usage"])
admin = require(Permission.USAGE_VIEW)


def _date(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise DomainError("usage.bad_date", "Data musi być w formacie ISO 8601.") from None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def filters(
    since: str | None = None,
    until: str | None = None,
    process_id: str | None = Query(default=None, max_length=2000),
    agent_id: str | None = Query(default=None, max_length=2000),
    user_id: str | None = Query(default=None, max_length=2000),
    model: str | None = Query(default=None, max_length=2000),
    source: str | None = Query(default=None, max_length=2000),
    runtime: str | None = Query(default=None, max_length=32),
) -> usage_stats.Filters:
    if any(x not in SOURCES for x in listing.picked(source)):
        raise DomainError("usage.bad_source", "Nieznane źródło wywołania.")
    return usage_stats.Filters(
        since=_date(since),
        until=_date(until),
        process_id=process_id or None,
        agent_id=agent_id or None,
        user_id=user_id or None,
        model=model or None,
        source=source or None,
        runtime=runtime or None,
    )


@router.get("/summary")
async def usage_summary(
    tz_offset: int = 0,
    f: usage_stats.Filters = Depends(filters),
    _: Principal = Depends(admin),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    return await usage_stats.summary(s, f, tz_offset)


@router.get("/groups")
async def usage_groups(
    by: Literal["process", "agent", "user", "model", "source"] = "agent",
    sort: Literal["cost", "tokens", "calls", "avg_ms", "max_ms"] = "cost",
    order: Literal["asc", "desc"] = "desc",
    limit: int = 25,
    offset: int = 0,
    f: usage_stats.Filters = Depends(filters),
    _: Principal = Depends(admin),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    limit, offset = page_params(limit, offset, 100)
    return await usage_stats.groups(s, f, by, sort, order == "desc", limit, offset)


@router.get("/calls")
async def usage_calls(
    sort: Literal["created", "cost", "tokens", "duration", "turns"] = "created",
    order: Literal["asc", "desc"] = "desc",
    limit: int = 25,
    offset: int = 0,
    f: usage_stats.Filters = Depends(filters),
    _: Principal = Depends(admin),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    limit, offset = page_params(limit, offset, 100)
    return await usage_stats.calls(s, f, sort, order == "desc", limit, offset)


@router.get("/models")
async def usage_models(
    _: Principal = Depends(admin), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    return {"items": await usage_stats.models(s)}
