# SPDX-License-Identifier: LicenseRef-ABPM
"""Magazyn śladów w bazie, wspólny dla wszystkich węzłów API.

Wiersz „w toku” powstaje przed pytaniem do usługi i jest zarazem prawem do zostawienia śladu. Zapis w usłudze usuwa
wszystkie jej wiersze, więc odczyt rozpoczęty przed zapisem nie ma już czego uzupełnić swoim wynikiem.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from datetime import datetime, timedelta
from typing import Any, Literal

from sqlalchemy import ColumnElement, delete, exists, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core import crypto
from app.core.db import utcnow
from modules.identity import new_id
from modules.runtime import AgentRun
from modules.services import BUSY, Found, Question, Seen, Ticket
from modules.traces.models import Trace, TraceCounter, TraceWrite

log = logging.getLogger(__name__)

#: zapas ponad limit czasu usługi, po którym porzucony odczyt albo zapis przestaje się liczyć
LEASE_MARGIN = 15
WRITE_MARGIN = 60
#: po zapisie o niepewnym wyniku usługa może go jeszcze wykonać, więc tyle sekund nie ma śladów
UNCERTAIN_SECONDS = 120
#: najwięcej wyników jednej usługi, starsze znikają
MAX_PER_SERVICE = 200
PURGE_EVERY = 60.0


def _key(q: Question, owner_id: str) -> str:
    raw = json.dumps(
        [owner_id, q.service_id, q.operation, q.args, q.scope],
        sort_keys=True,
        ensure_ascii=False,
        default=str,
    )
    return hashlib.sha256(raw.encode()).hexdigest()


def _context(trace_id: str) -> str:
    return f"trace:{trace_id}"


def _open(row: Trace) -> dict[str, Any] | None:
    try:
        value = crypto.unseal({crypto.SEALED: row.content}, _context(row.id))
    except Exception:  # np. po zmianie klucza instalacji: pytamy usługę
        return None
    return value if isinstance(value, dict) else None


def _writing(service_id: str, now: datetime) -> ColumnElement[bool]:
    return exists().where(TraceWrite.service_id == service_id, TraceWrite.until > now)


class Traces:
    """Implementacja portu ``services.TraceStore``."""

    def __init__(self, sessionmaker: async_sessionmaker[AsyncSession]) -> None:
        self.sessionmaker = sessionmaker

    async def look(self, q: Question, *, fresh: bool) -> Found:
        async with self.sessionmaker() as s:
            owner = await s.scalar(select(AgentRun.owner_id).where(AgentRun.id == q.run_id))
            if not owner:
                return None  # bez właściciela nie ma zakresu, w którym wolno oddać wynik
            key, now = _key(q, owner), utcnow()
            row = await s.scalar(select(Trace).where(Trace.key == key))
            if row is not None and row.expires_at > now and not fresh:
                if row.content is None:
                    return BUSY
                result = _open(row)
                if result is not None:
                    seen = Seen(result, row.read_at)
                    await _count(s, q.service_id, q.operation, "hits")
                    return seen
            if row is not None:
                # tylko ten wiersz: w międzyczasie ktoś mógł wstawić nowy z tym samym kluczem
                await s.execute(delete(Trace).where(Trace.id == row.id))
            if await s.scalar(select(_writing(q.service_id, now))):
                await s.commit()
                return None
            ticket = Ticket(new_id())
            s.add(
                Trace(
                    id=ticket.id,
                    key=key,
                    service_id=q.service_id,
                    operation=q.operation,
                    run_id=q.run_id,
                    ttl=q.ttl,
                    read_at=now,
                    expires_at=now + timedelta(seconds=q.timeout + LEASE_MARGIN),
                )
            )
            try:
                await s.commit()
            except IntegrityError:  # drugi agent był szybszy
                await s.rollback()
                return BUSY
            return ticket

    async def keep(self, ticket: Ticket, result: dict[str, Any] | None) -> None:
        async with self.sessionmaker() as s:
            row = await s.get(Trace, ticket.id)
            if row is None or row.content is not None:
                return  # zapis w usłudze albo ``fresh`` unieważnił ten odczyt
            now, expires = utcnow(), row.read_at + timedelta(seconds=row.ttl)
            pending = (Trace.id == ticket.id, Trace.content.is_(None))
            stored = 0
            if result is not None and expires > now:
                sealed = crypto.seal(result, _context(ticket.id))[crypto.SEALED]
                done = await s.execute(
                    update(Trace)
                    .where(*pending, ~_writing(row.service_id, now))
                    .values(content=sealed, expires_at=expires)
                    .execution_options(synchronize_session=False)
                )
                stored = done.rowcount  # type: ignore[attr-defined]
            if stored:
                extra = (
                    select(Trace.id)
                    .where(Trace.service_id == row.service_id, Trace.content.is_not(None))
                    .order_by(Trace.read_at.desc(), Trace.id)
                    .offset(MAX_PER_SERVICE)
                )
                old = list(await s.scalars(extra))
                if old:
                    await s.execute(delete(Trace).where(Trace.id.in_(old)))
            else:
                await s.execute(
                    delete(Trace).where(*pending).execution_options(synchronize_session=False)
                )
            await s.commit()

    async def count_read(self, service_id: str, operation: str) -> None:
        async with self.sessionmaker() as s:
            await _count(s, service_id, operation, "reads")

    async def begin_write(self, service_id: str, timeout: int) -> str:
        async with self.sessionmaker() as s:
            write_id = new_id()
            until = utcnow() + timedelta(seconds=timeout + WRITE_MARGIN)
            s.add(TraceWrite(id=write_id, service_id=service_id, until=until))
            await s.flush()
            await s.execute(delete(Trace).where(Trace.service_id == service_id))
            await s.commit()
            return write_id

    async def end_write(self, service_id: str, write_id: str | None, *, settled: bool) -> None:
        async with self.sessionmaker() as s:
            await s.execute(delete(Trace).where(Trace.service_id == service_id))
            if write_id is not None:
                mine = TraceWrite.id == write_id
                if settled:
                    await s.execute(delete(TraceWrite).where(mine))
                else:
                    until = utcnow() + timedelta(seconds=UNCERTAIN_SECONDS)
                    await s.execute(update(TraceWrite).where(mine).values(until=until))
            await s.commit()


async def _count(
    s: AsyncSession, service_id: str, operation: str, field: Literal["hits", "reads"]
) -> None:
    column = getattr(TraceCounter, field)
    bump = (
        update(TraceCounter)
        .where(TraceCounter.service_id == service_id, TraceCounter.operation == operation)
        .values({field: column + 1})
    )
    if not (await s.execute(bump)).rowcount:  # type: ignore[attr-defined]
        s.add(TraceCounter(service_id=service_id, operation=operation, **{field: 1}))
    try:
        await s.commit()
    except IntegrityError:  # pierwszy wiersz wstawił ktoś inny
        await s.rollback()
        await s.execute(bump)
        await s.commit()


async def counters(s: AsyncSession, service_id: str) -> list[dict[str, Any]]:
    rows = await s.scalars(
        select(TraceCounter)
        .where(TraceCounter.service_id == service_id)
        .order_by(TraceCounter.operation)
    )
    return [{"operation": r.operation, "hits": r.hits, "reads": r.reads} for r in rows]


async def purge_expired(sessionmaker: async_sessionmaker[AsyncSession]) -> None:
    """Usuwa treść po czasie ważności, porzucone odczyty „w toku” i dawne zapisy."""
    now = utcnow()
    async with sessionmaker() as s:
        await s.execute(delete(Trace).where(Trace.expires_at <= now))
        await s.execute(delete(TraceWrite).where(TraceWrite.until <= now))
        await s.commit()


async def purge_loop(sessionmaker: async_sessionmaker[AsyncSession]) -> None:
    while True:
        try:
            await purge_expired(sessionmaker)
        except Exception:
            log.exception("Czyszczenie śladów zawiodło")
        await asyncio.sleep(PURGE_EVERY)
