# SPDX-License-Identifier: LicenseRef-ABPM
"""Grupy użytkowników: zarządzanie (administrator) i wyszukiwanie do wyboru przy przydzielaniu zadań."""

from __future__ import annotations

from typing import Any

from sqlalchemy import ColumnElement, delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Conflict, Issue, NotFound, ValidationFailed
from modules.identity.models import ResourceGroupShare, User, UserGroup, UserGroupMember

MAX_MEMBERS = 500


def _invalid(message: str, field: str) -> ValidationFailed:
    return ValidationFailed(message, [Issue("group.invalid", message, field)])


async def _members(s: AsyncSession, group_id: str) -> list[dict[str, str]]:
    rows = await s.execute(
        select(User.id, User.username, User.display_name)
        .join(UserGroupMember, UserGroupMember.user_id == User.id)
        .where(UserGroupMember.group_id == group_id)
        .order_by(func.lower(User.display_name))
    )
    return [{"id": i, "username": u, "display_name": d} for i, u, d in rows.all()]


async def to_dict(s: AsyncSession, group: UserGroup, *, members: bool = False) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": group.id,
        "name": group.name,
        "description": group.description,
        "member_count": await s.scalar(
            select(func.count())
            .select_from(UserGroupMember)
            .where(UserGroupMember.group_id == group.id)
        )
        or 0,
    }
    if members:
        out["members"] = await _members(s, group.id)
    return out


async def get(s: AsyncSession, group_id: str) -> UserGroup:
    group = await s.get(UserGroup, group_id)
    if group is None:
        raise NotFound("grupa", group_id)
    return group


async def find(
    s: AsyncSession, q: str = "", limit: int = 10, offset: int = 0, ids: list[str] | None = None
) -> dict[str, Any]:
    """Grupy z szukaniem i stronami (``ids`` zamiast tego zwraca wskazane, do pokazania nazw)."""
    where: list[ColumnElement[bool]] = []
    if ids is not None:
        where.append(UserGroup.id.in_(ids))
    needle = q.strip().lower()
    if needle:
        where.append(func.lower(UserGroup.name).contains(needle, autoescape=True))
    total = await s.scalar(select(func.count()).select_from(UserGroup).where(*where)) or 0
    rows = await s.scalars(
        select(UserGroup)
        .where(*where)
        .order_by(func.lower(UserGroup.name))
        .limit(limit)
        .offset(offset)
    )
    return {"items": [await to_dict(s, g) for g in rows], "total": total}


async def _check_name(s: AsyncSession, name: str, group_id: str | None = None) -> str:
    name = " ".join(name.split())
    if not name:
        raise _invalid("Podaj nazwę grupy.", "name")
    taken = await s.scalar(select(UserGroup.id).where(func.lower(UserGroup.name) == name.lower()))
    if taken is not None and taken != group_id:
        raise Conflict("group.exists", "Grupa o tej nazwie już istnieje.")
    return name


async def _set_members(s: AsyncSession, group_id: str, user_ids: list[str]) -> None:
    wanted = list(dict.fromkeys(user_ids))
    if len(wanted) > MAX_MEMBERS:
        raise _invalid(f"Grupa może mieć najwyżej {MAX_MEMBERS} osób.", "user_ids")
    known = set(await s.scalars(select(User.id).where(User.id.in_(wanted)))) if wanted else set()
    if known != set(wanted):
        raise _invalid("Wskazano nieistniejące konto.", "user_ids")
    await s.execute(delete(UserGroupMember).where(UserGroupMember.group_id == group_id))
    s.add_all(UserGroupMember(group_id=group_id, user_id=uid) for uid in wanted)


async def create(
    s: AsyncSession, name: str, description: str = "", user_ids: list[str] | None = None
) -> UserGroup:
    group = UserGroup(name=await _check_name(s, name), description=description.strip())
    s.add(group)
    await s.flush()
    await _set_members(s, group.id, user_ids or [])
    await s.flush()
    return group


async def update(
    s: AsyncSession,
    group_id: str,
    *,
    name: str | None = None,
    description: str | None = None,
    user_ids: list[str] | None = None,
) -> UserGroup:
    group = await get(s, group_id)
    if name is not None:
        group.name = await _check_name(s, name, group.id)
    if description is not None:
        group.description = description.strip()
    if user_ids is not None:
        await _set_members(s, group.id, user_ids)
    await s.flush()
    return group


async def delete_group(s: AsyncSession, group_id: str) -> UserGroup:
    group = await get(s, group_id)
    await s.execute(delete(UserGroupMember).where(UserGroupMember.group_id == group.id))
    await s.execute(delete(ResourceGroupShare).where(ResourceGroupShare.group_id == group.id))
    await s.delete(group)
    await s.flush()
    return group


async def ids_of_user(s: AsyncSession, user_id: str) -> frozenset[str]:
    rows = await s.scalars(
        select(UserGroupMember.group_id).where(UserGroupMember.user_id == user_id)
    )
    return frozenset(rows)


async def resolve_people(s: AsyncSession, ids: list[str]) -> tuple[list[str], list[str]]:
    """Identyfikatory osób albo grup (pomieszane, np. z parametrów procesu): ``(osoby, grupy)`` istniejące,
    aktywne osoby, bez powtórzeń i w kolejności podania. Nieznane identyfikatory odpadają."""
    wanted = list(dict.fromkeys(i for i in ids if i))[:500]
    if not wanted:
        return [], []
    users = set(
        await s.scalars(select(User.id).where(User.id.in_(wanted), User.is_active.is_(True)))
    )
    groups = set(await s.scalars(select(UserGroup.id).where(UserGroup.id.in_(wanted))))
    return [i for i in wanted if i in users], [i for i in wanted if i in groups]


async def member_ids(s: AsyncSession, group_ids: list[str]) -> list[str]:
    """Aktywni członkowie grup (bez powtórzeń), do osobnego zadania dla każdej osoby."""
    if not group_ids:
        return []
    rows = await s.scalars(
        select(UserGroupMember.user_id)
        .join(User, User.id == UserGroupMember.user_id)
        .where(UserGroupMember.group_id.in_(group_ids), User.is_active.is_(True))
        .order_by(func.lower(User.display_name))
    )
    return list(dict.fromkeys(rows))


__all__ = [
    "MAX_MEMBERS",
    "create",
    "delete_group",
    "find",
    "get",
    "ids_of_user",
    "member_ids",
    "resolve_people",
    "to_dict",
    "update",
]
