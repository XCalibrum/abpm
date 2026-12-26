# SPDX-License-Identifier: LicenseRef-ABPM
"""Warstwa danych próby (port ``objects.overlay.Layer``): zmiany rekordów w tabeli ``twin_records``."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import crypto, world
from app.core.db import begin_write
from modules import objects
from modules.objects import ObjectDef
from modules.twin.models import TwinRecord

Shadow = objects.overlay.Shadow

#: najwięcej rekordów zmienionych w jednym świecie (warstwa jest czytana w całości przy każdym zapytaniu)
MAX_LAYER = 5000


def _here() -> world.World:
    here = world.current()
    if here is None:  # warstwa poza światem oznaczałaby pomyłkę w kodzie, więc niczego nie zwraca
        raise world.WorldClosed(world.CLOSED, "Warstwa danych bliźniaka działa tylko w próbie.")
    return here


def shadow(row: TwinRecord) -> Shadow:
    return Shadow(
        record_id=row.record_id,
        object_id=row.object_id,
        data=objects.records.open_values(row.object_id, row.data, row.record_id),
        def_version=row.def_version,
        created_by=row.created_by,
        created_at=row.created_at,
        updated_at=row.updated_at,
        created=row.created,
        deleted=row.deleted,
    )


class RecordLayer:
    """Implementacja portu. Świat bierze z kontekstu, więc nie da się zapytać o cudzy."""

    async def all(self, s: AsyncSession, object_id: str) -> dict[str, Shadow]:
        rows = await s.scalars(
            select(TwinRecord)
            .where(TwinRecord.world_id == _here().id, TwinRecord.object_id == object_id)
            .order_by(TwinRecord.created_at, TwinRecord.record_id)
        )
        return {r.record_id: shadow(r) for r in rows}

    async def one(self, s: AsyncSession, record_id: str) -> Shadow | None:
        row = await self._row(s, record_id)
        return shadow(row) if row is not None else None

    async def put(self, s: AsyncSession, obj: ObjectDef, shadow: Shadow) -> None:
        row = await self._row(s, shadow.record_id)
        if row is None:
            count = await s.scalar(
                select(func.count())
                .select_from(TwinRecord)
                .where(TwinRecord.world_id == _here().id)
            )
            if (count or 0) >= MAX_LAYER:
                world.forbid("twin.layer", f"Próba zmieniła już {MAX_LAYER} rekordów.")
            row = TwinRecord(world_id=_here().id, record_id=shadow.record_id)
            self._fill(row, obj, shadow)
            await begin_write(s)
            try:
                async with s.begin_nested():
                    s.add(row)
                return
            except IntegrityError:  # równoległa gałąź zapisała ten rekord chwilę wcześniej
                row = await self._row(s, shadow.record_id)
                if row is None:
                    raise
        self._fill(row, obj, shadow)
        await s.flush()

    @staticmethod
    async def _row(s: AsyncSession, record_id: str) -> TwinRecord | None:
        return await s.scalar(
            select(TwinRecord)
            .where(TwinRecord.world_id == _here().id, TwinRecord.record_id == record_id)
            .execution_options(populate_existing=True)
        )

    @staticmethod
    def _fill(row: TwinRecord, obj: ObjectDef, shadow: Shadow) -> None:
        row.object_id = shadow.object_id
        row.data = objects.records.seal_values(obj, shadow.data, shadow.record_id)
        row.def_version = shadow.def_version
        row.created_by = shadow.created_by
        row.created_at = shadow.created_at
        row.updated_at = shadow.updated_at
        row.created, row.deleted = shadow.created, shadow.deleted


async def reseal(s: AsyncSession) -> int:
    """Rotacja klucza: zaszyfrowane wartości warstwy zapisane na bieżącym kluczu. Liczba rekordów."""
    changed = 0
    known: dict[str, ObjectDef | None] = {}
    for row in list(await s.scalars(select(TwinRecord))):
        if not any(crypto.is_sealed(v) for v in (row.data or {}).values()):
            continue
        if row.object_id not in known:
            known[row.object_id] = await s.get(ObjectDef, row.object_id)
        obj = known[row.object_id]
        if obj is None:
            continue  # obiekt usunięty na stałe, tej próby nie da się już pokazać
        plain = objects.records.open_values(row.object_id, row.data, row.record_id)
        row.data = objects.records.seal_values(obj, plain, row.record_id)
        changed += 1
    await s.commit()
    return changed
