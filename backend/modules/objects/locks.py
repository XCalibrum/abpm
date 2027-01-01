# SPDX-License-Identifier: LicenseRef-ABPM
"""Blokady rekordów i dziennik cofania dla transakcji na rozgałęzieniu procesu.

Każda droga zapisu rekordu (``records.create_record``, ``update_record``, ``delete_record``) przechodzi przez ten
moduł. Zapis zablokowanego rekordu kończy się ``RecordLocked``, chyba że zapisuje posiadacz blokady. Silnik procesów
przedstawia się kontekstem ``writing(Writer(...))``: w transakcji (``scope``) zapis zakłada blokadę i dopisuje obraz
rekordu sprzed zmiany do dziennika, z którego ``rollback`` go odtwarza. Odczyt nigdy nie czeka.
"""

from __future__ import annotations

import contextlib
from collections.abc import Awaitable, Callable, Iterator
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified, set_committed_value

from app.core.db import utcnow
from app.core.errors import Conflict
from modules import audit
from modules.objects import indexing
from modules.objects.models import ObjectDef, ObjectRecord, RecordLock, RunWriteJournal

__all__ = [
    "RecordLock",
    "RecordLocked",
    "Writer",
    "claim",
    "ensure_free",
    "lock_of",
    "release",
    "rollback",
    "scopes",
    "writing",
]


@dataclass(frozen=True)
class Writer:
    """Kto zapisuje: przebieg procesu, a w transakcji także jej zakres (przebieg i krok „Rozdziel”)."""

    run_id: str
    #: nazwa pokazywana innym, gdy trafią na blokadę
    label: str
    scope: str | None = None
    fork_id: str = ""
    #: czy wolno przejąć cudzą blokadę z tej samej transakcji (zakończona gałąź, przebieg nadrzędny)
    may_take: Callable[[AsyncSession, RecordLock], Awaitable[bool]] | None = None


_writer: ContextVar[Writer | None] = ContextVar("record_writer", default=None)


def current_writer() -> Writer | None:
    """Kto zapisuje rekordy w tym miejscu (krok procesu). ``scope`` ustawia krok „Rozdziel” z wycofywaniem."""
    return _writer.get()


@contextlib.contextmanager
def writing(writer: Writer) -> Iterator[None]:
    token = _writer.set(writer)
    try:
        yield
    finally:
        _writer.reset(token)


class RecordLocked(Conflict):
    def __init__(self, record_id: str, owner_run_id: str, holder: str) -> None:
        super().__init__(
            "objects.record_locked",
            f"Rekord jest zmieniany przez przebieg {holder}. Spróbuj ponownie, gdy przebieg skończy.",
        )
        self.record_id = record_id
        self.owner_run_id = owner_run_id
        self.holder = holder


async def lock_of(s: AsyncSession, record_id: str) -> RecordLock | None:
    return await s.get(RecordLock, record_id, populate_existing=True)


async def _allowed(s: AsyncSession, lock: RecordLock, run_id: str | None) -> bool:
    writer = _writer.get()
    if writer is None:
        # narzędzia agenta tego samego przebiegu
        return run_id is not None and run_id == lock.owner_run_id
    if writer.scope != lock.scope_run_id:
        return False
    if writer.run_id == lock.owner_run_id:
        return True
    return writer.may_take is not None and await writer.may_take(s, lock)


async def ensure_free(s: AsyncSession, record_id: str, run_id: str | None = None) -> None:
    """Odmawia zapisu rekordu zablokowanego przez kogoś innego."""
    lock = await lock_of(s, record_id)
    if lock is not None and not await _allowed(s, lock, run_id):
        raise RecordLocked(record_id, lock.owner_run_id, lock.holder)


async def claim(
    s: AsyncSession, obj: ObjectDef, rec: ObjectRecord, *, created: bool, before: dict[str, Any]
) -> None:
    """W transakcji: blokada rekordu i wpis do dziennika (w tej samej transakcji bazy co zapis).
    ``before`` to dane w postaci przechowywanej w bazie (pola poufne zaszyfrowane)."""
    writer = _writer.get()
    if writer is None or writer.scope is None:
        return
    lock = await lock_of(s, rec.id)
    if lock is None:
        s.add(
            RecordLock(
                record_id=rec.id,
                object_id=obj.id,
                scope_run_id=writer.scope,
                fork_id=writer.fork_id,
                owner_run_id=writer.run_id,
                holder=writer.label[:200],
            )
        )
    else:
        lock.owner_run_id, lock.holder = writer.run_id, writer.label[:200]
    s.add(
        RunWriteJournal(
            scope_run_id=writer.scope,
            fork_id=writer.fork_id,
            branch_run_id=writer.run_id,
            object_id=obj.id,
            record_id=rec.id,
            op="created" if created else "updated",
            before=before,
            def_version=rec.def_version,
        )
    )
    try:
        await s.flush()
    except IntegrityError:  # ktoś zablokował rekord w tej samej chwili
        raise RecordLocked(rec.id, "", "innego procesu") from None


async def release(s: AsyncSession, scope: str, fork_id: str | None = None) -> None:
    """Zatwierdzenie transakcji: dziennik i blokady znikają, zapisy zostają."""
    for model in (RunWriteJournal, RecordLock):
        where = [model.scope_run_id == scope]
        if fork_id is not None:
            where.append(model.fork_id == fork_id)
        await s.execute(delete(model).where(*where))


async def rollback(
    s: AsyncSession,
    scope: str,
    fork_id: str | None = None,
    *,
    owners: set[str] | None = None,
) -> int:
    """Odtwarza dziennik od końca (``owners``: tylko zapisy tych przebiegów) i zwalnia ich blokady.
    Zwraca liczbę cofniętych rekordów."""
    where = [RunWriteJournal.scope_run_id == scope]
    if fork_id is not None:
        where.append(RunWriteJournal.fork_id == fork_id)
    if owners is not None:
        where.append(RunWriteJournal.branch_run_id.in_(owners))
    entries = list(
        await s.scalars(select(RunWriteJournal).where(*where).order_by(RunWriteJournal.seq.desc()))
    )
    touched: set[str] = set()
    for entry in entries:
        await _undo(s, entry)
        touched.add(entry.record_id)
        await s.delete(entry)
    await s.flush()
    for record_id in touched:
        lock = await lock_of(s, record_id)
        if lock is None:
            continue
        # wcześniejszy zapis innej gałęzi tej transakcji nadal trzyma rekord
        left = await s.scalar(
            select(RunWriteJournal)
            .where(RunWriteJournal.scope_run_id == scope, RunWriteJournal.record_id == record_id)
            .order_by(RunWriteJournal.seq.desc())
            .limit(1)
        )
        if left is None:
            await s.delete(lock)
        else:
            lock.owner_run_id = left.branch_run_id
    await s.flush()
    return len(touched)


async def _undo(s: AsyncSession, entry: RunWriteJournal) -> None:
    from modules.objects.records import open_values  # import cykliczny: records używa blokad

    rec = await s.get(ObjectRecord, entry.record_id, populate_existing=True)
    obj = await s.get(ObjectDef, entry.object_id)
    if rec is None or obj is None:
        return
    if entry.op == "created":
        rec.deleted_at = utcnow()
        await indexing.drop_record(s, rec.id)
        await s.flush()
    else:
        rec.data = entry.before
        flag_modified(rec, "data")
        rec.def_version, rec.updated_at, rec.deleted_at = entry.def_version, utcnow(), None
        await s.flush()
        set_committed_value(rec, "data", open_values(obj.id, entry.before, rec.id))
        await indexing.index_record(s, obj, rec)
    audit.record(
        s,
        action="object_record.rollback",
        actor_type=audit.ActorType.SYSTEM,
        actor_id=f"run:{entry.branch_run_id}",
        run_id=entry.branch_run_id,
        target_type="object_record",
        target_id=rec.id,
        data={"object_id": entry.object_id, "op": entry.op},
    )


async def scopes(s: AsyncSession) -> set[str]:
    """Przebiegi, które mają otwartą transakcję."""
    return set(await s.scalars(select(RecordLock.scope_run_id))) | set(
        await s.scalars(select(RunWriteJournal.scope_run_id))
    )
