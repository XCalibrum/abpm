# SPDX-License-Identifier: LicenseRef-ABPM
"""Warstwa danych bliźniaka: rekordy czyta się z bazy, a zmiany zostają w warstwie próby.

Warstwę prowadzi moduł ``twin`` (port ``Layer``, wpięty w ``wiring``). Poza światem ``active`` zwraca ``None`` i nic
się nie zmienia. W świecie bez wpiętej warstwy każda praca na rekordach jest odrzucana, a nie idzie do bazy.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol

from sqlalchemy.ext.asyncio import AsyncSession

from app.core import world
from modules.objects.models import ObjectDef, ObjectRecord


@dataclass
class Shadow:
    """Rekord w warstwie próby. ``created``: powstał w próbie, ``deleted``: w próbie go nie ma."""

    record_id: str
    object_id: str
    data: dict[str, Any]
    def_version: int
    created_by: str
    created_at: datetime
    updated_at: datetime
    created: bool = False
    deleted: bool = False

    def as_record(self) -> ObjectRecord:
        """Rekord w pamięci (bez sesji), taki sam jak odczytany z bazy."""
        return ObjectRecord(
            id=self.record_id,
            object_id=self.object_id,
            def_version=self.def_version,
            data=dict(self.data),
            created_by=self.created_by,
            created_at=self.created_at,
            updated_at=self.updated_at,
            deleted_at=self.updated_at if self.deleted else None,
        )


class Layer(Protocol):
    async def all(self, s: AsyncSession, object_id: str) -> dict[str, Shadow]:
        """Rekordy obiektu zmienione w bieżącym świecie: ``{id rekordu: Shadow}``."""
        ...

    async def one(self, s: AsyncSession, record_id: str) -> Shadow | None: ...

    async def put(self, s: AsyncSession, obj: ObjectDef, shadow: Shadow) -> None: ...


#: wpinane w ``app.wiring`` (moduł ``twin``)
PROVIDER: Layer | None = None


def active() -> Layer | None:
    """Warstwa bieżącego świata, ``None`` poza światem."""
    if world.current() is None:
        return None
    if PROVIDER is None:
        world.forbid("objects", "Bliźniak nie ma warstwy danych, więc nie pracuje na rekordach.")
    return PROVIDER


async def live_ids(s: AsyncSession, object_id: str, ids: set[str]) -> tuple[set[str], set[str]]:
    """``(żywe w warstwie, zmienione w warstwie)`` spośród podanych rekordów. Poza światem dwa puste zbiory."""
    layer = active()
    if layer is None:
        return set(), set()
    touched = {k: v for k, v in (await layer.all(s, object_id)).items() if k in ids}
    return {k for k, v in touched.items() if not v.deleted}, set(touched)


async def save_new(
    s: AsyncSession,
    layer: Layer,
    obj: ObjectDef,
    record_id: str,
    data: dict[str, Any],
    created_by: str,
) -> ObjectRecord:
    now = world.now()
    shadow = Shadow(record_id, obj.id, data, obj.version, created_by, now, now, created=True)
    await layer.put(s, obj, shadow)
    return shadow.as_record()


async def save_change(
    s: AsyncSession,
    layer: Layer,
    obj: ObjectDef,
    rec: ObjectRecord,
    data: dict[str, Any],
    *,
    deleted: bool = False,
) -> ObjectRecord:
    known = await layer.one(s, rec.id)
    shadow = Shadow(
        rec.id,
        obj.id,
        data,
        obj.version,
        rec.created_by,
        rec.created_at,
        world.now(),
        created=known.created if known else False,
        deleted=deleted,
    )
    await layer.put(s, obj, shadow)
    return shadow.as_record()
