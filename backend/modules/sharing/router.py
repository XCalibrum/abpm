# SPDX-License-Identifier: LicenseRef-ABPM
"""API udostępniania: widoczność, użytkownicy z dostępem i zależności zasobu (zmienia właściciel albo administrator)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.deps import db_session
from modules.identity import Permission, Principal, groups
from modules.identity.deps import current_user
from modules.sharing import service

router = APIRouter(prefix="/sharing", tags=["sharing"])


class VisibilityIn(BaseModel):
    visibility: str = Field(max_length=8)


class GroupsIn(BaseModel):
    group_ids: list[str] = Field(default_factory=list, max_length=service.MAX_USERS)


class UsersIn(BaseModel):
    user_ids: list[str] = Field(default_factory=list, max_length=service.MAX_USERS)


def _external(request: Request) -> service.Lookup | None:
    """Rodzaje z dodatków rozpoznaje ``app.state.external_kinds`` (podpina ``app.main``)."""
    return getattr(request.app.state, "external_kinds", None)


@router.get("/users")
async def users(
    q: str = "",
    limit: int = Query(default=10, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    ids: str | None = Query(default=None, max_length=2000),
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    wanted = [i for i in (ids or "").split(",") if i] if ids is not None else None
    return await service.find_users(s, p, q, limit, offset, ids=wanted)


@router.get("/people")
async def find_people(
    q: str = "",
    limit: int = Query(default=10, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    ids: str | None = Query(default=None, max_length=2000),
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Jak ``/users``, ale z własnym kontem: wybór osób do przydziału zadania albo do grupy."""
    wanted = [i for i in ids.split(",") if i] if ids is not None else None
    return await service.find_users(s, p, q, limit, offset, include_self=True, ids=wanted)


@router.get("/groups")
async def find_groups(
    q: str = "",
    limit: int = Query(default=10, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    ids: str | None = Query(default=None, max_length=2000),
    _: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Wybór grupy do przydziału zadania: z szukaniem i stronami (``ids`` = tylko wskazane, do pokazania nazw)."""
    wanted = [i for i in ids.split(",") if i] if ids is not None else None
    return await groups.find(s, q, limit, offset, wanted)


@router.get("/access/{kind}")
async def access_summary(
    kind: str,
    user_id: str = Query(max_length=64),
    q: str = Query(default="", max_length=200),
    limit: int = Query(default=10, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    include_public: bool = False,
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Podsumowanie dostępu użytkownika do elementów jednego rodzaju (tylko dla zarządzających użytkownikami)."""
    p.require(Permission.USER_MANAGE)
    return await service.access_of(
        s, user_id, kind, q, limit, offset, include_public=include_public
    )


@router.get("/{kind}/{item_id}")
async def get(
    kind: str,
    item_id: str,
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
    external: service.Lookup | None = Depends(_external),
) -> dict[str, Any]:
    return await service.details(s, p, kind, item_id, external=external)


@router.put("/{kind}/{item_id}/visibility")
async def visibility(
    kind: str,
    item_id: str,
    body: VisibilityIn,
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
    external: service.Lookup | None = Depends(_external),
) -> dict[str, Any]:
    out = await service.set_visibility(s, p, kind, item_id, body.visibility, external=external)
    await s.commit()
    return out


@router.put("/{kind}/{item_id}/users")
async def set_users(
    kind: str,
    item_id: str,
    body: UsersIn,
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
    external: service.Lookup | None = Depends(_external),
) -> dict[str, Any]:
    out = await service.set_users(s, p, kind, item_id, body.user_ids, external=external)
    await s.commit()
    return out


@router.put("/{kind}/{item_id}/groups")
async def set_groups(
    kind: str,
    item_id: str,
    body: GroupsIn,
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
    external: service.Lookup | None = Depends(_external),
) -> dict[str, Any]:
    out = await service.set_groups(s, p, kind, item_id, body.group_ids, external=external)
    await s.commit()
    return out
