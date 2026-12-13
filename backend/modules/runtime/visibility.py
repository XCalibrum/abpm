# SPDX-License-Identifier: LicenseRef-ABPM
"""Kto widzi przebieg agenta (OWASP API1, dostęp do cudzego obiektu po identyfikatorze).

Administrator widzi i zmienia wszystkie, audytor tylko widzi wszystkie. Pozostali: własne przebiegi
(rozmowy, delegacje, naprawy) i przebiegi wewnątrz przebiegów procesów, które sami uruchomili albo których proces
należy do nich. Cudzy przebieg wygląda jak nieistniejący (404).

Tabele modułów ``engine`` i ``processes`` są czytane bez importu modułu (runtime leży niżej w zależnościach).
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import ColumnElement, Select, column, exists, or_, select, table
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFound
from modules.identity import Permission, Principal, access
from modules.runtime.models import AgentRun

_process_runs = table("process_runs", column("id"), column("owner_id"), column("process_id"))
_processes = table("processes", column("id"), column("owner_id"))


def sees_all(p: Principal) -> bool:
    return access.is_admin(p) or p.can(Permission.AUDIT_READ)


def _my_process_runs(user_id: str) -> Select[Any]:
    """Id przebiegów procesów, które użytkownik uruchomił albo których proces jest jego."""
    mine = select(_processes.c.id).where(_processes.c.owner_id == user_id)
    return select(_process_runs.c.id).where(
        or_(_process_runs.c.owner_id == user_id, _process_runs.c.process_id.in_(mine))
    )


def visible_clause(p: Principal) -> ColumnElement[bool] | None:
    """Warunek listy przebiegów agentów (``None`` = bez ograniczeń)."""
    if sees_all(p):
        return None
    return or_(
        AgentRun.owner_id == p.user_id, AgentRun.context_ref.in_(_my_process_runs(p.user_id))
    )


async def can_access(s: AsyncSession, p: Principal, run: AgentRun, *, edit: bool = False) -> bool:
    if access.is_admin(p) or (run.owner_id is not None and run.owner_id == p.user_id):
        return True
    if not edit and p.can(Permission.AUDIT_READ):
        return True
    if not run.context_ref:
        return False
    found = _my_process_runs(p.user_id).where(_process_runs.c.id == run.context_ref)
    return bool(await s.scalar(select(exists(found))))


async def ensure(s: AsyncSession, p: Principal, run: AgentRun, *, edit: bool = False) -> AgentRun:
    if not await can_access(s, p, run, edit=edit):
        raise NotFound("uruchomienie", run.id)
    return run
