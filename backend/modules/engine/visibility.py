# SPDX-License-Identifier: LicenseRef-ABPM
"""Kto widzi przebieg procesu (OWASP API1, dostęp do cudzego obiektu po identyfikatorze).

Administrator widzi i zmienia wszystkie, audytor tylko widzi wszystkie. Pozostali: przebiegi, które sami
uruchomili, i przebiegi procesów, których są właścicielami (autor procesu śledzi jego pracę). Cudzy przebieg
wygląda jak nieistniejący (404). Ta sama zasada obowiązuje przebiegi agentów wewnątrz procesu
(``modules.runtime.visibility``).
"""

from __future__ import annotations

from sqlalchemy import ColumnElement, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import DomainError
from modules.engine.models import ProcessRun
from modules.identity import Permission, Principal, access
from modules.processes import Process


def sees_all(p: Principal) -> bool:
    return access.is_admin(p) or p.can(Permission.AUDIT_READ)


def visible_clause(p: Principal) -> ColumnElement[bool] | None:
    """Warunek listy przebiegów (``None`` = bez ograniczeń)."""
    if sees_all(p):
        return None
    mine = select(Process.id).where(Process.owner_id == p.user_id)
    return or_(ProcessRun.owner_id == p.user_id, ProcessRun.process_id.in_(mine))


async def can_access(s: AsyncSession, p: Principal, run: ProcessRun, *, edit: bool = False) -> bool:
    if run.world_id is not None:
        return False  # przebieg próbny widać tylko w bliźniaku (moduł ``twin`` sam sprawdza, czyj to świat)
    if access.is_admin(p) or run.owner_id == p.user_id:
        return True
    if not edit and p.can(Permission.AUDIT_READ):
        return True
    if not run.process_id:
        return False
    process = await s.get(Process, run.process_id)
    return process is not None and process.owner_id == p.user_id


async def ensure(
    s: AsyncSession, p: Principal, run: ProcessRun, *, edit: bool = False
) -> ProcessRun:
    if not await can_access(s, p, run, edit=edit):
        raise DomainError("not_found", "Nie znaleziono: przebieg procesu.", status_code=404)
    return run
