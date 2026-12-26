# SPDX-License-Identifier: LicenseRef-ABPM
"""Przyjęcie zadania („Biorę to”): kto je ma, oddanie, przejęcie i wygaśnięcie po bezczynności.

Przyjęcie nie jest wymagane do odpowiedzi (starsze aplikacje i zadania z jedną osobą działają jak dawniej),
ale odpowiedź na zadanie przyjęte przez kogoś innego jest odrzucana. Wszystkie zmiany to warunkowe ``UPDATE``,
więc z dwóch równoczesnych prób wygrywa jedna, także przy dwóch węzłach API.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, cast

from sqlalchemy import ColumnElement, CursorResult, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import utcnow
from app.core.errors import Conflict
from modules import audit, presence
from modules.human.models import HumanTask
from modules.identity import Principal, User, groups

#: po tylu minutach bez aktywności przyjęcie wygasa i zadanie jest znów wolne
CLAIM_IDLE = timedelta(minutes=30)
KIND = "task"


def holder(task: HumanTask) -> str | None:
    """Osoba, która ma zadanie teraz (``None``, gdy wolne albo przyjęcie wygasło)."""
    if task.claimed_by is None or task.claim_seen_at is None:
        return None
    return task.claimed_by if task.claim_seen_at >= utcnow() - CLAIM_IDLE else None


def free_for(user_id: str, now: datetime) -> ColumnElement[bool]:
    """``holder(task) in (None, user_id)`` w SQL (także warunek przyjęcia)."""
    return or_(
        HumanTask.claimed_by.is_(None),
        HumanTask.claim_seen_at.is_(None),
        HumanTask.claimed_by == user_id,
        HumanTask.claim_seen_at < now - CLAIM_IDLE,
    )


async def name_of(s: AsyncSession, user_id: str) -> str:
    return str(await s.scalar(select(User.display_name).where(User.id == user_id)) or "")


class Taken(Conflict):
    """409 ``human.claimed``. ``holder_name`` pozwala innemu kanałowi (aplikacje) zbudować własny komunikat."""

    def __init__(self, holder_name: str) -> None:
        self.holder_name = holder_name
        who = holder_name or "inna osoba"
        super().__init__(
            "human.claimed",
            f"Zadanie ma teraz: {who}. Przejmij je w XBPM, żeby odpowiedzieć. Wpisany tekst zostaje.",
        )


async def taken_error(s: AsyncSession, task: HumanTask) -> Conflict:
    return Taken(await name_of(s, task.claimed_by or ""))


def closed_error() -> Conflict:
    return Conflict("human.closed", "To zadanie zostało już zamknięte.")


async def _write(
    s: AsyncSession, task: HumanTask, values: dict[str, Any], *where: ColumnElement[bool]
) -> bool:
    """Warunkowy zapis otwartego zadania. ``True``, gdy warunek był spełniony."""
    result = await s.execute(
        update(HumanTask)
        .where(HumanTask.id == task.id, HumanTask.status == "open", *where)
        .values(**values)
        .execution_options(synchronize_session=False)
    )
    changed = cast("CursorResult[Any]", result).rowcount == 1
    await s.refresh(task)
    if changed:
        await presence.touch(s, KIND, task.id)
    return changed


async def close_if_free(s: AsyncSession, actor: Principal, task: HumanTask) -> None:
    """Zamyka zadanie, o ile nadal jest otwarte i nie ma go ktoś inny (ochrona przed równoczesną odpowiedzią)."""
    if not await _write(s, task, {"status": "done"}, free_for(actor.user_id, utcnow())):
        raise closed_error() if task.status != "open" else await taken_error(s, task)


def _audit(s: AsyncSession, actor: Principal, task: HumanTask, action: str, **data: Any) -> None:
    audit.record(
        s,
        action=action,
        actor_type=audit.ActorType.USER,
        actor_id=actor.user_id,
        target_type="task",
        target_id=task.id,
        run_id=task.run_id,
        data=data,
    )


async def claim(
    s: AsyncSession, actor: Principal, task: HumanTask, *, take_from: str | None = None
) -> None:
    """Przyjmuje zadanie. Cudze przejmuje tylko z ``take_from`` (identyfikator osoby, którą pokazał ekran):
    gdy w międzyczasie zadanie ma już kto inny, przejęcie się nie udaje. ``task`` jest już sprawdzone
    (``service.get_to_decide``)."""
    now = utcnow()
    current = holder(task)
    if task.status != "open":
        raise closed_error()
    where = free_for(actor.user_id, now)
    if take_from and current and current != actor.user_id:
        where = or_(where, HumanTask.claimed_by == take_from)
    since = task.claimed_at if current == actor.user_id else now
    values = {"claimed_by": actor.user_id, "claimed_at": since, "claim_seen_at": now}
    if not await _write(s, task, values, where):
        raise closed_error() if task.status != "open" else await taken_error(s, task)
    if current != actor.user_id:
        _audit(s, actor, task, "task.claim", taken_from=current)


async def renew(s: AsyncSession, actor: Principal, task: HumanTask) -> bool:
    """Puls przyjmującego. ``False``, gdy zadanie ma już kto inny albo zostało zamknięte."""
    return await _write(s, task, {"claim_seen_at": utcnow()}, HumanTask.claimed_by == actor.user_id)


async def release(s: AsyncSession, actor: Principal, task: HumanTask) -> None:
    """Oddaje zadanie (tylko swoje; administrator może też cudze)."""
    where = [] if actor.can("*") else [HumanTask.claimed_by == actor.user_id]
    values = {"claimed_by": None, "claimed_at": None, "claim_seen_at": None}
    if task.claimed_by is None:
        return
    if await _write(s, task, values, *where):
        _audit(s, actor, task, "task.release")


async def is_shared(s: AsyncSession, task: HumanTask) -> bool:
    """Czy zadanie może rozstrzygnąć więcej niż jedna osoba (wtedy przyjęcie ma sens)."""
    given = task.assignees or {}
    users = list(given.get("user_ids") or [])
    group_ids = list(given.get("group_ids") or [])
    if users or group_ids:
        return len({*users, *await groups.member_ids(s, group_ids)}) > 1
    count = await s.scalar(select(func.count()).select_from(User).where(User.is_active.is_(True)))
    return int(count or 0) > 1


async def names(s: AsyncSession, user_ids: list[str]) -> dict[str, str]:
    if not user_ids:
        return {}
    rows = await s.execute(select(User.id, User.display_name).where(User.id.in_(user_ids)))
    return {uid: name for uid, name in rows.all()}


def to_dict(task: HumanTask, viewer: Principal, known: dict[str, str]) -> dict[str, Any] | None:
    """Przyjęcie do API (``None``, gdy zadanie wolne)."""
    who = holder(task)
    if who is None or task.status != "open" or task.claimed_at is None:
        return None
    return {
        "user_id": who,
        "name": known.get(who, ""),
        "since": task.claimed_at.isoformat(),
        "mine": who == viewer.user_id,
    }
