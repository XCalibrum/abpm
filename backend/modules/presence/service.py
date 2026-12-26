# SPDX-License-Identifier: LicenseRef-ABPM
"""Obecność przy elementach i znacznik zmian.

Moduł nie zna procesów ani zadań. ``app/wiring.py`` rejestruje, kto widzi i edytuje element (``ACCESS``) oraz
które modele są śledzone (``watch``). Śledzenie działa na zdarzeniu ORM ``after_flush``, więc obejmuje zapisy
z API, Budowniczego i silnika w tej samej transakcji. Zapisy zbiorcze (``update()``) wołają ``touch`` same.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import delete, event, select
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from app.core import world
from app.core.db import utcnow
from app.core.errors import DomainError, NotFound
from modules.identity import Principal, User
from modules.presence.models import ElementChange, ElementPresence

#: po tylu sekundach bez pulsu ślad znika (klient pulsuje co 15 s)
PRESENCE_TTL = timedelta(seconds=45)

#: rodzaj → (sesja, osoba, identyfikator, czy do edycji) → czy wolno
AccessCheck = Callable[[AsyncSession, Principal, str, bool], Awaitable[bool]]
ACCESS: dict[str, AccessCheck] = {}
WATCHED: dict[type[Any], str] = {}


def watch(model: type[Any], kind: str) -> None:
    WATCHED[model] = kind


def _upsert(dialect: str, kind: str, element_id: str) -> Any:
    insert = postgresql.insert if dialect == "postgresql" else sqlite.insert
    stmt = insert(ElementChange).values(kind=kind, element_id=element_id, stamp=utcnow())
    return stmt.on_conflict_do_update(
        index_elements=["kind", "element_id"], set_={"stamp": stmt.excluded.stamp}
    )


def _mark(conn: Connection, items: set[tuple[str, str]]) -> None:
    for kind, element_id in sorted(items):
        conn.execute(_upsert(conn.dialect.name, kind, element_id))


@event.listens_for(Session, "after_flush")
def _track(session: Session, _context: Any) -> None:
    if not WATCHED or world.current() is not None:  # próby w bliźniaku nikt nie ogląda na żywo
        return
    items: set[tuple[str, str]] = set()
    for obj in [*session.new, *session.deleted]:
        if kind := WATCHED.get(type(obj)):
            items.add((kind, obj.id))
    for obj in session.dirty:
        kind = WATCHED.get(type(obj))
        if kind and session.is_modified(obj, include_collections=False):
            items.add((kind, obj.id))
    if items:
        _mark(session.connection(), items)


async def touch(s: AsyncSession, kind: str, element_id: str) -> None:
    """Zmiana zapisana z pominięciem ORM (np. ``update()``)."""
    if world.current() is not None:
        return
    conn = await s.connection()
    await conn.execute(_upsert(conn.dialect.name, kind, element_id))


async def changes_since(s: AsyncSession, since: datetime) -> list[tuple[str, str, datetime]]:
    rows = await s.scalars(
        select(ElementChange).where(ElementChange.stamp >= since).order_by(ElementChange.stamp)
    )
    return [(r.kind, r.element_id, r.stamp) for r in rows]


async def allowed(
    s: AsyncSession, actor: Principal, kind: str, element_id: str, *, edit: bool = False
) -> bool:
    check = ACCESS.get(kind)
    if check is None:
        return False
    try:
        return await check(s, actor, element_id, edit)
    except DomainError:
        return False


async def others(
    s: AsyncSession, actor: Principal, kind: str, element_id: str
) -> list[dict[str, Any]]:
    """Inni, którzy właśnie pracują nad elementem."""
    rows = await s.execute(
        select(ElementPresence.user_id, User.display_name, ElementPresence.since)
        .join(User, User.id == ElementPresence.user_id)
        .where(
            ElementPresence.kind == kind,
            ElementPresence.element_id == element_id,
            ElementPresence.user_id != actor.user_id,
            ElementPresence.seen_at >= utcnow() - PRESENCE_TTL,
        )
        .order_by(ElementPresence.since)
    )
    return [{"user_id": u, "name": n, "since": at.isoformat()} for u, n, at in rows.all()]


async def look(
    s: AsyncSession, actor: Principal, kind: str, element_id: str
) -> list[dict[str, Any]]:
    if not await allowed(s, actor, kind, element_id):
        raise NotFound("element", element_id)
    return await others(s, actor, kind, element_id)


async def heartbeat(
    s: AsyncSession, actor: Principal, kind: str, element_id: str
) -> list[dict[str, Any]]:
    """Puls „jestem tu”. Ślad zostawia tylko osoba z prawem edycji, a zagląda każdy, kto element widzi."""
    if not await allowed(s, actor, kind, element_id):
        raise NotFound("element", element_id)
    if await allowed(s, actor, kind, element_id, edit=True):
        now = utcnow()
        insert = (
            postgresql.insert
            if (await s.connection()).dialect.name == "postgresql"
            else sqlite.insert
        )
        stmt = insert(ElementPresence).values(
            kind=kind, element_id=element_id, user_id=actor.user_id, since=now, seen_at=now
        )
        row = await s.get(ElementPresence, (kind, element_id, actor.user_id))
        keep = row is not None and row.seen_at >= now - PRESENCE_TTL
        changes: dict[str, Any] = {"seen_at": stmt.excluded.seen_at}
        if not keep:
            changes["since"] = stmt.excluded.since
        await s.execute(
            stmt.on_conflict_do_update(
                index_elements=["kind", "element_id", "user_id"], set_=changes
            )
        )
        # stare ślady tego elementu (zamknięte karty) sprzątamy przy okazji
        await s.execute(
            delete(ElementPresence).where(
                ElementPresence.kind == kind,
                ElementPresence.element_id == element_id,
                ElementPresence.seen_at < now - PRESENCE_TTL,
            )
        )
    return await others(s, actor, kind, element_id)


async def leave(s: AsyncSession, actor: Principal, kind: str, element_id: str) -> None:
    await s.execute(
        delete(ElementPresence).where(
            ElementPresence.kind == kind,
            ElementPresence.element_id == element_id,
            ElementPresence.user_id == actor.user_id,
        )
    )
