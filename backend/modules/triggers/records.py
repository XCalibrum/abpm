# SPDX-License-Identifier: LicenseRef-ABPM
"""Usługa „Rekord zewnętrzny”: odpytuje obiekt zewnętrzny o rekordy zmienione od ostatniego razu i każdy zapisuje jako
zdarzenie (procesy z bloczkiem „Zdarzenie” startują po jednym na rekord).

Usługę zakłada i usuwa obiekt: ustawienie pola daty zmiany w źródle obiektu (``External.changed_field``) zakłada ją,
wyczyszczenie pola albo usunięcie obiektu ją usuwa (``sync``, wpięte w ``objects.EXTERNAL_HOOKS``). Człowiek zmienia w
niej nazwę, nazwę zdarzenia, odstęp odpytywania i włącza albo wyłącza.

Pierwsze odpytanie tylko zapamiętuje najnowszą datę zmiany, więc procesy startują dla zmian późniejszych. Kolejne czytają
rekordy z datą zmiany od zapamiętanej (włącznie), od najstarszej. Ten sam rekord z tą samą datą zmiany to to samo
zdarzenie (klucz idempotencji), dlatego rekordy z identyczną datą nie startują drugi raz.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import DomainError
from modules import objects
from modules.identity import new_id
from modules.triggers.models import RecordWatchState, TriggerEvent, TriggerService

log = logging.getLogger("abpm.triggers.records")

RECORD = "record"
REFUSED = (
    "Usługę „Rekord zewnętrzny” zakłada i usuwa obiekt zewnętrzny: wyczyść w nim pole daty zmiany."
)
DEFAULT_MINUTES, MIN_MINUTES, MAX_MINUTES = 5, 1, 24 * 60
#: najwięcej rekordów jednego odpytania (reszta przy następnym)
BATCH = 200


def clean_config(old: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    """Człowiek zmienia tylko odstęp odpytywania. Obiekt i pole należą do obiektu."""
    raw = config.get("interval_minutes", old.get("interval_minutes", DEFAULT_MINUTES))
    if isinstance(raw, bool) or not isinstance(raw, int) or not MIN_MINUTES <= raw <= MAX_MINUTES:
        raise DomainError(
            "triggers.record_interval",
            f"Odstęp odpytywania to od {MIN_MINUTES} do {MAX_MINUTES} minut.",
            status_code=422,
        )
    return {**old, "interval_minutes": raw}


async def _free_name(s: AsyncSession, name: str) -> str:
    base, n = name[:110], 1
    while await s.scalar(select(TriggerService.id).where(TriggerService.name == name)):
        n += 1
        name = f"{base} ({n})"
    return name


async def remove(s: AsyncSession, svc: TriggerService) -> None:
    from modules.triggers.service import _forget

    await s.execute(delete(TriggerEvent).where(TriggerEvent.service_id == svc.id))
    await s.execute(delete(RecordWatchState).where(RecordWatchState.service_id == svc.id))
    await _forget(s, svc.id)
    await s.delete(svc)
    await s.flush()


async def sync(s: AsyncSession, object_id: str, obj: objects.ObjectDef | None) -> None:
    """Usługa obiektu zgodna z jego źródłem: jest, gdy obiekt ma pole daty zmiany, inaczej znika."""
    svc = await s.scalar(select(TriggerService).where(TriggerService.object_id == object_id))
    ext = objects.external.of(obj) if obj is not None else None
    if ext is None or not ext.changed_field:
        if svc is not None:
            await remove(s, svc)
        return
    assert obj is not None
    if svc is None:
        s.add(
            TriggerService(
                id=new_id(),
                name=await _free_name(s, f"Rekord: {obj.name}"),
                kind=RECORD,
                event_name=f"rekord: {obj.name}"[:120],
                enabled=True,
                object_id=obj.id,
                config={"field": ext.changed_field, "interval_minutes": DEFAULT_MINUTES},
                owner_id=obj.owner_id,
            )
        )
        await s.flush()
        return
    if svc.config.get("field") != ext.changed_field:
        # inne pole to inna miara zmian: zaczyna od nowa, od teraz
        svc.config = {**svc.config, "field": ext.changed_field}
        await s.execute(delete(RecordWatchState).where(RecordWatchState.service_id == svc.id))
        await s.flush()


async def describe(s: AsyncSession, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Dokłada usługom „Rekord zewnętrzny” nazwę obiektu i stan odpytywania."""
    for item in items:
        if item["kind"] != RECORD:
            continue
        obj = await s.get(objects.ObjectDef, str(item.get("object_id") or ""))
        state = await s.get(RecordWatchState, item["id"])
        item["record"] = {
            "object_id": item.get("object_id"),
            "object_name": obj.name if obj is not None else None,
            "field": item["config"].get("field"),
            "mark": state.mark if state else None,
            "last_at": state.last_at.isoformat() if state and state.last_at else None,
            "next_at": state.next_at.isoformat() if state else None,
        }
    return items


async def due(sessionmaker: async_sessionmaker[AsyncSession], now: datetime) -> list[str]:
    """Usługi, których termin minął, przejęte atomowo (drugi węzeł ich nie odpyta)."""
    async with sessionmaker() as s:
        rows = [
            (
                v.id,
                str(v.config.get("field") or ""),
                int(v.config.get("interval_minutes") or DEFAULT_MINUTES),
            )
            for v in await s.scalars(
                select(TriggerService).where(
                    TriggerService.kind == RECORD, TriggerService.enabled.is_(True)
                )
            )
        ]
    taken: list[str] = []
    for sid, field, minutes in rows:
        async with sessionmaker() as s:
            state = await s.get(RecordWatchState, sid)
            if state is None or state.field != field:
                if state is None:
                    s.add(RecordWatchState(service_id=sid, field=field, next_at=now, seen=[]))
                else:
                    state.field, state.mark, state.seen, state.next_at = field, None, [], now
                try:
                    await s.commit()
                except IntegrityError:
                    await s.rollback()
                    continue
                state = await s.get(RecordWatchState, sid)
                if state is None:
                    continue
            if state.next_at > now:
                continue
            claimed = await s.execute(
                update(RecordWatchState)
                .where(
                    RecordWatchState.service_id == sid, RecordWatchState.next_at == state.next_at
                )
                .values(next_at=now + timedelta(minutes=minutes), last_at=now)
            )
            await s.commit()
            if getattr(claimed, "rowcount", 0) == 1:
                taken.append(sid)
    return taken


def _payload(obj: objects.ObjectDef, rec: objects.ObjectRecord, changed: Any) -> dict[str, Any]:
    """Pola rekordu pod swoimi kluczami (wypełniają parametry procesu o tych nazwach) i jego id do parametru „Rekord”."""
    return {**(rec.data or {}), "rekord_id": rec.id, "obiekt": obj.name, "zmieniono": changed}


async def poll(sessionmaker: async_sessionmaker[AsyncSession], service_id: str) -> list[str]:
    """Jedno odpytanie: nowe zdarzenia (ich id) dla rekordów zmienionych od ostatniego razu."""
    from modules.triggers.service import ingest

    async with sessionmaker() as s:
        svc = await s.get(TriggerService, service_id)
        state = await s.get(RecordWatchState, service_id)
        if svc is None or state is None or svc.kind != RECORD:
            return []
        try:
            obj = objects.live(await objects.get(s, str(svc.object_id)))
            field = state.field
            if state.mark is None:
                newest = await objects.external.changed_since(s, obj, None, 1)
                mark = str((newest[0].data or {}).get(field) or "") if newest else ""
                # rekordy z tą samą datą co najnowszy już są „widziane”: start liczy zmiany późniejsze
                same = await objects.external.changed_since(s, obj, mark, BATCH) if mark else []
                state.mark = mark
                state.seen = [r.id for r in same if str((r.data or {}).get(field)) == mark]
                svc.last_error = None
                await s.commit()
                return []
            rows = await objects.external.changed_since(s, obj, state.mark, BATCH)
        except DomainError as exc:
            svc.last_error = exc.message[:2000]
            await s.commit()
            return []
        fresh: list[str] = []
        start, seen = state.mark, set(state.seen or [])
        mark = start
        for rec in rows:
            changed = (rec.data or {}).get(field)
            if changed in (None, "") or (str(changed) == start and rec.id in seen):
                continue
            event, new = await ingest(
                s, svc, _payload(obj, rec, changed), f"{rec.id}|{changed}"[:200], "RECORD"
            )
            if new:
                fresh.append(event.id)
            if not mark or str(changed) > mark:
                mark, seen = str(changed), set()
            if str(changed) == mark:
                seen.add(rec.id)
        stuck = len(rows) >= BATCH and all(str((r.data or {}).get(field)) == start for r in rows)
        state = await s.get(RecordWatchState, service_id)
        svc = await s.get(TriggerService, service_id)
        if state is not None and svc is not None:
            state.mark, state.seen = mark, sorted(seen)[:BATCH]
            svc.last_error = (
                f"Ponad {BATCH} rekordów ma tę samą datę zmiany ({mark}). Użyj pola z dokładniejszym czasem."
                if stuck
                else None
            )
            await s.commit()
        return fresh
